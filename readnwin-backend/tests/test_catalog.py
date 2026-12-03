def test_public_books_list(client, sample_book):
    response = client.get("/api/books/")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] >= 1
    titles = [book["title"] for book in body["books"]]
    assert sample_book.title in titles


def test_public_book_detail(client, sample_book):
    response = client.get(f"/api/books/{sample_book.id}")
    assert response.status_code == 200, response.text
    assert response.json()["book"]["title"] == sample_book.title


def test_public_book_search(client, sample_book):
    response = client.get("/api/books/", params={"search": "Test-Driven"})
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_unknown_book_returns_404(client):
    assert client.get("/api/books/99999999").status_code == 404
