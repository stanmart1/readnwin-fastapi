def test_cart_requires_authentication(client, sample_book):
    response = client.post("/cart/add", json={"book_id": sample_book.id, "quantity": 1})
    assert response.status_code == 401


def test_cart_lifecycle(client, user_headers, sample_book):
    added = client.post(
        "/cart/add",
        json={"book_id": sample_book.id, "quantity": 2},
        headers=user_headers,
    )
    assert added.status_code == 200, added.text

    listing = client.get("/cart/", headers=user_headers)
    assert listing.status_code == 200, listing.text
    items = listing.json()
    assert len(items) == 1
    assert items[0]["book_id"] == sample_book.id
    assert items[0]["quantity"] == 2

    item_id = items[0]["id"]
    removed = client.delete(f"/cart/{item_id}", headers=user_headers)
    assert removed.status_code == 200, removed.text

    assert client.get("/cart/", headers=user_headers).json() == []


def test_clear_cart_route(client, user_headers, sample_book):
    added = client.post(
        "/cart/add",
        json={"book_id": sample_book.id, "quantity": 1},
        headers=user_headers,
    )
    assert added.status_code == 200, added.text

    cleared = client.delete("/cart/clear", headers=user_headers)
    assert cleared.status_code == 200, cleared.text
    assert client.get("/cart/", headers=user_headers).json() == []
