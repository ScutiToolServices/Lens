"""The package: documents, Lens and the HTTP connector. No model is loaded."""

import asyncio
import io

import httpx
import pypdfium2 as pdfium
import pytest
from PIL import Image

from scuti_lens import EngineFailed, FileRejected, HttpConnector, Lens, PageText, PaddleConnector
from scuti_lens.documents import fit_image, page_count, render_page


def png(width=60, height=40, color="white") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


def pdf(pages=2, size=100) -> bytes:
    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(size, size)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


class Fake:
    """A connector that answers with the size of each image it was given."""

    def __init__(self, delay: float = 0.0):
        self.seen: list[tuple[int, int]] = []
        self.delay = delay

    async def recognize(self, image: bytes) -> PageText:
        await asyncio.sleep(self.delay)
        with Image.open(io.BytesIO(image)) as opened:
            self.seen.append(opened.size)
        return PageText(f"{self.seen[-1][0]}x{self.seen[-1][1]}", 90.0)

    async def identity(self):
        return "fake:1"

    async def ready(self):
        return True


def test_documents_reject_bad_input():
    assert page_count(png(), max_pages=1, max_pixels=10_000) == 1
    assert page_count(pdf(3), max_pages=3, max_pixels=10_000) == 3
    for data, limits in ((b"plain text", (5, 10_000)), (png(), (5, 100)), (pdf(3), (2, 10_000)),
                         (b"%PDF-broken", (5, 10_000))):
        with pytest.raises(FileRejected):
            page_count(data, max_pages=limits[0], max_pixels=limits[1])


def test_render_keeps_pdf_under_the_pixel_limit():
    with Image.open(io.BytesIO(render_page(pdf(1, 1000), 1, dpi=200, max_pixels=1_000_000))) as image:
        assert image.width * image.height <= 1_000_000
    with pytest.raises(FileRejected):
        render_page(pdf(1), 2, dpi=72, max_pixels=1_000_000)


def test_fit_image_reencodes_only_when_needed():
    buffer = io.BytesIO()
    Image.effect_noise((200, 200), 100).save(buffer, format="PNG")  # noise: PNG is larger than JPEG
    noisy = buffer.getvalue()
    assert fit_image(noisy) is noisy
    smaller = fit_image(noisy, limit=len(noisy) - 1)
    assert smaller.startswith(b"\xff\xd8") and len(smaller) < len(noisy)
    with pytest.raises(FileRejected):
        fit_image(noisy, limit=100)


async def test_read_pdf_and_page_selection():
    lens = Lens(Fake(), dpi=72)
    reading = await lens.read(pdf(3), pages=[3, 1])
    assert [page.number for page in reading.pages] == [1, 3]
    assert reading.page_count == 3 and reading.text == "100x100\n\n100x100" and reading.model == "fake:1"
    for bad in ([], [0], [4], [1, 1], [True]):
        with pytest.raises(FileRejected):
            await lens.read(pdf(3), pages=bad)


async def test_regions_are_cropped_and_validated(tmp_path):
    lens = Lens(Fake(), max_regions=2)
    path = tmp_path / "image.png"
    path.write_bytes(png(60, 40))
    reading = await lens.read(path, regions=[(0, 0, 10, 20), (10, 0, 60, 40)])
    assert reading.text == "10x20\n50x40"
    assert reading.pages[0].regions[0].box == (0, 0, 10, 20)
    for bad in ([(0, 0, 61, 40)], [(5, 5, 5, 6)], [(0, 0, 1, 1)] * 3, [(0.0, 0, 1, 1)]):
        with pytest.raises(FileRejected):
            await lens.read(png(60, 40), regions=bad)
    with pytest.raises(FileRejected):
        await lens.read(pdf(1), regions=[(0, 0, 10, 10)])


async def test_limits_and_deadline():
    with pytest.raises(FileRejected):
        await Lens(Fake(), max_bytes=10).read(png())
    with pytest.raises(FileRejected):
        await Lens(Fake(), max_result_chars=3).read(png())
    with pytest.raises(EngineFailed):
        await Lens(Fake(delay=5), timeout_s=0.2).read(png())


async def test_one_recognition_at_a_time():
    class Counting(Fake):
        running = peak = 0

        async def recognize(self, image):
            self.running += 1
            self.peak = max(self.peak, self.running)
            try:
                return await super().recognize(image)
            finally:
                self.running -= 1

    fake = Counting(delay=0.05)
    lens = Lens(fake)
    await asyncio.gather(lens.read(png()), lens.read(png()), lens.read(png()))
    assert fake.peak == 1


async def test_builtin_without_weights_is_not_ready(tmp_path):
    connector = PaddleConnector(tmp_path)
    assert await connector.ready() is False
    with pytest.raises(EngineFailed):
        await connector.recognize(png())


def remote(handler, token="secret"):
    return HttpConnector("http://router/", token, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_http_connector_reads_and_identifies():
    def handler(request):
        assert request.headers["authorization"] == "Bearer secret"
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "stt", "slot": "stt"}, {"id": "ocr-1", "slot": "ocr"}]})
        assert request.url.path == "/v1/ocr" and b'name="file"' in request.read()
        return httpx.Response(200, json={"text": "hi", "confidence": 50, "model": "ocr-1"})

    connector = remote(handler)
    assert await connector.recognize(png()) == PageText("hi", 50.0)
    assert await connector.identity() == "http:http://router:ocr-1"
    assert await connector.ready() is True


@pytest.mark.parametrize("status, expected", [(422, FileRejected), (500, EngineFailed), (302, EngineFailed)])
async def test_http_connector_errors(status, expected):
    connector = remote(lambda request: httpx.Response(status, text="private /srv/path"))
    with pytest.raises(expected) as caught:
        await connector.recognize(png())
    assert "private" not in str(caught.value)
    assert await connector.identity() is None and await connector.ready() is False


@pytest.mark.parametrize("body", [b"not json", b'{"text": 1, "model": "m", "confidence": null}',
                                  b'{"text": "a", "model": "m", "confidence": 500}', b'{"text": "a"}'])
async def test_http_connector_refuses_unreadable_replies(body):
    with pytest.raises(EngineFailed):
        await remote(lambda request: httpx.Response(200, content=body)).recognize(png())
