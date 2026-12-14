import io

from openpyxl import Workbook


def _upload(client, auth, filename, data, **form):
    return client.post("/api/recipients/parse", headers=auth, content_type="multipart/form-data",
                       data={"file": (io.BytesIO(data), filename), **form})


def test_csv_detects_column_validates_and_dedupes(client, auth):
    csv_data = ("Full Name,Company,E-mail Address\n"
                "Ann,Acme,ann@example.com\n"
                "Bob,Acme,BOB@Example.com\n"
                "Ann again,Acme,ANN@example.COM\n"
                "Bad,Acme,not-an-email\n"
                "Bad2,Acme,joe@@example.com\n"
                ",,\n"
                "Cy,Beta,cy@example.org\n").encode()
    res = _upload(client, auth, "list.csv", csv_data)
    assert res.status_code == 200, res.json
    body = res.json
    assert body["email_column"] == 2
    assert [v["email"] for v in body["valid"]] == ["ann@example.com", "bob@example.com", "cy@example.org"]
    assert body["valid"][0]["name"] == "Ann"
    assert body["summary"] == {"valid": 3, "invalid": 2, "duplicates": 1}
    assert {i["value"] for i in body["invalid"]} == {"not-an-email", "joe@@example.com"}


def test_csv_without_header_and_semicolons(client, auth):
    res = _upload(client, auth, "raw.csv", b"x;user1@gmail.com\ny;user2@gmail.com\nz;user3@gmail.com\n")
    assert res.status_code == 200, res.json
    assert res.json["summary"]["valid"] == 3


def test_xlsx_upload(client, auth):
    wb = Workbook()
    ws = wb.active
    ws.append(["Name", "Email"])
    for i in range(1, 5):
        ws.append([f"User {i}", f"user{i}@gmail.com"])
    ws.append(["Dup", "user1@gmail.com"])
    buf = io.BytesIO()
    wb.save(buf)
    res = _upload(client, auth, "list.xlsx", buf.getvalue())
    assert res.status_code == 200, res.json
    assert res.json["summary"] == {"valid": 4, "invalid": 0, "duplicates": 1}
    assert res.json["valid"][0] == {"email": "user1@gmail.com", "name": "User 1"}


def test_xls_upload(client, auth):
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sheet1")
    ws.write(0, 0, "email")
    for i, e in enumerate(["a@example.com", "b@example.com", "bad"], start=1):
        ws.write(i, 0, e)
    buf = io.BytesIO()
    wb.save(buf)
    res = _upload(client, auth, "legacy.xls", buf.getvalue())
    assert res.status_code == 200, res.json
    assert res.json["summary"] == {"valid": 2, "invalid": 1, "duplicates": 0}


def test_rejects_bad_files(client, auth):
    assert _upload(client, auth, "evil.exe", b"MZ....").status_code == 415
    assert _upload(client, auth, "fake.xlsx", b"just,text\n").status_code == 422
    assert _upload(client, auth, "empty.csv", b"").status_code == 422
    assert _upload(client, auth, "noemail.csv", b"a,b\nc,d\n").status_code == 422


def test_import_and_export_recipients(client, auth):
    from tests.conftest import make_campaign
    cid = make_campaign(client, auth, [])
    res = client.post(f"/api/campaigns/{cid}/recipients", headers=auth, json={"recipients": [
        {"email": "a@example.com", "name": "A"}, {"email": "A@EXAMPLE.com"}, {"email": "nope"}, {"email": "b@example.com"}]})
    assert res.json["added"] == 2 and res.json["duplicates"] == 1 and len(res.json["invalid"]) == 1
    # importing the same list again adds nothing
    res = client.post(f"/api/campaigns/{cid}/recipients", headers=auth, json={"recipients": ["a@example.com"]})
    assert res.json["added"] == 0 and res.json["duplicates"] == 1

    listing = client.get(f"/api/campaigns/{cid}/recipients", headers=auth).json
    assert listing["total"] == 2
    rid = listing["items"][0]["id"]
    assert client.delete(f"/api/campaigns/{cid}/recipients/{rid}", headers=auth).status_code == 200
    assert client.get(f"/api/campaigns/{cid}/recipients", headers=auth).json["total"] == 1

    csv_res = client.get(f"/api/campaigns/{cid}/recipients/export?format=csv", headers=auth)
    assert csv_res.status_code == 200 and b"b@example.com" in csv_res.data
    xlsx_res = client.get(f"/api/campaigns/{cid}/recipients/export?format=xlsx", headers=auth)
    assert xlsx_res.status_code == 200 and xlsx_res.data[:2] == b"PK"
