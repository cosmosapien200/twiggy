async def test_root_shows_the_easter_egg_without_a_login(client):
    page = await client.get("/")

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "Twiggy backend running here" in page.text
    assert "<strong>Smelly Cat" in page.text
    assert 'src="/team.webp"' in page.text


async def test_the_picture_is_served_and_kept_by_browsers(client):
    picture = await client.get("/team.webp")

    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/webp"
    assert "max-age" in picture.headers["cache-control"]
    assert picture.content.startswith(b"RIFF")


async def test_unknown_addresses_are_still_not_found(client):
    assert (await client.get("/nope")).status_code == 404
