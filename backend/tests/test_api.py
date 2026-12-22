from conftest import SQUARE

CSV = "year,crop,yield,yield_unit,area,area_unit,source\n2024,Corn,200,bu/ac,80,ac,Combine monitor\n"


def add_farm(client, name="Home quarter", **kw):
    r = client.post("/api/farms/drawn", json={"name": name, "country": "US", "geometry": SQUARE, "method": "drawn", **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_setup_runs_once_and_needs_the_key(client_for):
    from fastapi.testclient import TestClient
    from main import app
    client_for("admin")
    body = {"email": "x@example.com", "name": "X", "password": "long-enough-1"}
    assert TestClient(app).post("/api/setup", json={**body, "setup_key": "nope"}).status_code == 403
    assert TestClient(app).post("/api/setup", json={**body, "setup_key": "test-setup-key"}).status_code == 409


def test_everything_needs_sign_in(client_for):
    from fastapi.testclient import TestClient
    from main import app
    c = TestClient(app)
    for path in ("farms", "users", "contacts", "tasks", "activities", "layers", "staff"):
        assert c.get(f"/api/{path}").status_code == 401, path


def test_writes_from_another_site_are_refused(client_for):
    r = client_for("admin").post("/api/contacts", json={"name": "A"}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_farmer_sees_only_own_farms(client_for):
    admin, farmer = client_for("admin"), client_for("farmer")
    staff_farm, own = add_farm(admin), add_farm(farmer)
    assert [f["id"] for f in farmer.get("/api/farms").json()] == [own]
    for path in ("", "/facts/crops", "/yields", "/analysis/rotation"):
        assert farmer.get(f"/api/farms/{staff_farm}{path}").status_code == 404
    assert farmer.get("/api/users").status_code == 403


def test_farmer_records_reach_sales_only_when_shared(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    farm = add_farm(farmer)
    assert farmer.post(f"/api/farms/{farm}/yields", json={"csv": CSV, "save": True}).json()["saved"] == 1
    assert sales.get(f"/api/farms/{farm}").status_code == 404
    assert sales.patch(f"/api/farms/{farm}", json={"share_records": True}).status_code == 404
    assert admin.patch(f"/api/farms/{farm}", json={"share_records": True}).status_code == 403
    assert farmer.patch(f"/api/farms/{farm}", json={"share_records": True}).status_code == 200
    assert len(sales.get(f"/api/farms/{farm}/yields").json()) == 1


def test_private_records_on_a_staff_farm_are_counted_but_hidden(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    farm = add_farm(admin)
    farmer_id = next(u["id"] for u in admin.get("/api/users").json() if u["role"] == "farmer")
    assert admin.put(f"/api/farms/{farm}/farmer", json={"farmer_id": farmer_id}).status_code == 200
    farmer.post(f"/api/farms/{farm}/yields", json={"csv": CSV, "save": True})
    assert sales.get(f"/api/farms/{farm}/yields").json() == []
    assert sales.get(f"/api/farms/{farm}").json()["private_records"] == 1


def test_crm_is_shared_by_staff_and_hidden_from_farmers(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    note = sales.post("/api/activities", json={"kind": "visit", "body": "Met at the yard", "happened_on": "2026-05-01"})
    assert note.status_code == 200
    assert len(admin.get("/api/activities").json()) == 1
    assert farmer.get("/api/activities").json() == []
    assert farmer.delete(f"/api/activities/{note.json()['id']}").status_code == 404
    farmer.post("/api/tasks", json={"kind": "task", "title": "Order seed"})
    assert admin.get("/api/tasks").json() == []


def test_import_saves_nothing_when_a_row_is_wrong(client_for):
    admin = client_for("admin")
    farm = add_farm(admin)
    r = admin.post(f"/api/farms/{farm}/yields", json={"csv": CSV + "2024,Corn,abc,bu/ac,,,x\n", "save": True}).json()
    assert r["errors"] == [{"line": 3, "problem": "yield 'abc' is not a number"}] and "saved" not in r
    assert admin.get(f"/api/farms/{farm}/yields").json() == []


def test_unreachable_sources_show_as_errors_and_are_not_cached(client_for):
    import db
    admin = client_for("admin")
    farm = add_farm(admin)
    for kind in ("crops", "soil", "weather", "water"):
        assert {s["status"] for s in admin.get(f"/api/farms/{farm}/facts/{kind}").json()} == {"error"}, kind
    assert db.one("SELECT count(*) AS n FROM facts")["n"] == 0


def test_bad_boundaries(client_for):
    admin = client_for("admin")
    bowtie = {"type": "Polygon", "coordinates": [[[-93, 42], [-92.99, 42.01], [-92.99, 42], [-93, 42.01], [-93, 42]]]}
    europe = {"type": "Polygon", "coordinates": [[[10, 50], [10.1, 50], [10.1, 50.1], [10, 50]]]}
    for g in (bowtie, europe, {"type": "Point", "coordinates": [1, 2]}, {"type": "Polygon"}):
        r = admin.post("/api/farms/drawn", json={"name": "x", "country": "US", "geometry": g, "method": "drawn"})
        assert r.status_code == 422, g


def test_blocked_user_is_signed_out(client_for):
    admin, sales = client_for("admin"), client_for("sales")
    uid = next(u["id"] for u in admin.get("/api/users").json() if u["role"] == "sales")
    assert admin.patch(f"/api/users/{uid}", json={"active": False}).status_code == 200
    assert sales.get("/api/farms").status_code == 401


def test_login_locks_after_ten_failures(client_for):
    from fastapi.testclient import TestClient
    from main import app
    client_for("admin")
    c = TestClient(app)
    codes = [c.post("/api/login", json={"email": "admin@example.com", "password": "wrong"}).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_public_field_needs_no_saving_and_hides_owner_from_farmers(client_for, monkeypatch):
    from sources import parcels
    monkeypatch.setattr(parcels, "fetch", lambda method, url, **kw: {"features": [{"geometry": SQUARE, "properties": {
        "PARCELID": "7", "OwnerName": "A PERSON", "TaxYear": 2026}}]})
    admin, farmer = client_for("admin"), client_for("farmer")
    seen = admin.get("/api/public/mt-parcels/7").json()
    assert (seen["owner_name"], seen["boundary_as_of"], seen["saved_id"]) == ("A PERSON", "2026", None)
    assert farmer.get("/api/public/mt-parcels/7").json()["owner_name"] is None
    assert admin.get("/api/farms").json() == []
    assert admin.get("/api/public/mt-parcels/7/facts/soil").json()[0]["status"] == "error"
    saved = admin.post("/api/farms/from-source", json={"layer": "mt-parcels", "feature_id": "7", "name": "Home"}).json()
    assert admin.get("/api/public/mt-parcels/7").json()["saved_id"] == saved["id"]
    assert admin.get("/api/public/nope/7").status_code == 404


def test_admin_can_look_at_other_views_without_changing_anything(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    farmer_id = farmer.get("/api/session").json()["user"]["id"]
    farmer.post("/api/farms/drawn", json={"name": "Mine", "geometry": SQUARE, "country": "US", "method": "drawn"})
    farmer.post("/api/tasks", json={"kind": "task", "title": "Private task"})
    admin.post("/api/tasks", json={"kind": "task", "title": "Staff task"})

    as_farmer, as_sales = {"X-View-As": farmer_id}, {"X-View-As": "sales"}
    seen = admin.get("/api/session", headers=as_farmer).json()
    assert (seen["user"]["role"], seen["viewing"]) == ("farmer", farmer_id)
    assert len(admin.get("/api/farms", headers=as_farmer).json()) == 1
    assert admin.get("/api/farms", headers=as_sales).json() == []
    assert admin.get("/api/tasks", headers=as_farmer).json() == []
    assert len(admin.get("/api/tasks", headers=as_sales).json()) == 1
    assert admin.get("/api/users", headers=as_sales).status_code == 403
    assert admin.post("/api/tasks", json={"kind": "task", "title": "No"}, headers=as_sales).status_code == 403
    assert admin.get("/api/farms", headers={"X-View-As": "someone"}).status_code == 409
    assert admin.get("/api/session", headers={"X-View-As": "someone"}).json()["viewing"] is None

    assert sales.get("/api/farms", headers=as_farmer).status_code == 403
    mine = sales.get("/api/session", headers=as_farmer).json()
    assert (mine["user"]["role"], mine["views"], mine["viewing"]) == ("sales", None, None)


def test_crop_plans_follow_sharing_but_sales_stay_private(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    farm = add_farm(farmer)
    url = f"/api/farms/{farm}"
    plan = farmer.post(f"{url}/crop-plans", json={"year": 2026, "crop": "Corn", "seeded_on": "2026-05-02"}).json()
    assert farmer.get(f"{url}/crop-plans").json()[0]["crop"] == "corn"
    assert farmer.patch(f"{url}/crop-plans/{plan['id']}", json={"harvested_on": "2026-10-01"}).status_code == 422
    assert farmer.patch(f"{url}/crop-plans/{plan['id']}", json={"seeded_on": "2026-05-02", "harvested_on": "2026-10-01"}).status_code == 200
    sale = {"crop": "corn", "sold_on": "2026-11-01", "quantity": 1000, "unit": "bu", "price": 4.5, "currency": "USD"}
    sold = farmer.post(f"{url}/sales", json=sale).json()
    assert farmer.post(f"{url}/sales", json={**sale, "price": -1}).status_code == 422

    assert sales.get(f"{url}/crop-plans").status_code == 404
    farmer.patch(url, json={"share_records": True})
    assert len(sales.get(f"{url}/crop-plans").json()) == 1
    assert sales.delete(f"{url}/crop-plans/{plan['id']}").status_code == 404
    for other in (sales, admin):
        assert other.get(f"{url}/sales").json() == []
        assert other.delete(f"{url}/sales/{sold['id']}").status_code == 404
    assert farmer.delete(f"{url}/sales/{sold['id']}").status_code == 200


def test_deals_are_for_staff_only(client_for):
    admin, sales, farmer = client_for("admin"), client_for("sales"), client_for("farmer")
    deal = sales.post("/api/deals", json={"title": "Seed order", "value": 1200, "currency": "CAD"}).json()
    assert admin.get("/api/deals").json()[0]["stage"] == "new"
    assert admin.patch(f"/api/deals/{deal['id']}", json={"stage": "won"}).status_code == 200
    assert admin.patch(f"/api/deals/{deal['id']}", json={"stage": "maybe"}).status_code == 422
    assert farmer.get("/api/deals").status_code == 403
    assert farmer.delete(f"/api/deals/{deal['id']}").status_code == 403
    private = add_farm(farmer)
    assert sales.post("/api/deals", json={"title": "x", "farm_id": private}).status_code == 404
    hidden = admin.post("/api/deals", json={"title": "x", "farm_id": private}).json()
    assert len(sales.get("/api/deals").json()) == 1
    assert sales.delete(f"/api/deals/{hidden['id']}").status_code == 404
    assert sales.delete(f"/api/deals/{deal['id']}").status_code == 200


def test_my_data_holds_only_my_own(client_for):
    admin, farmer, other = client_for("admin"), client_for("farmer"), client_for("farmer", "other@example.com")
    farm = add_farm(farmer)
    farmer.post(f"/api/farms/{farm}/yields", json={"csv": CSV, "save": True})
    farmer.post("/api/contacts", json={"name": "My agronomist"})
    mine, theirs = farmer.get("/api/my-data").json(), other.get("/api/my-data").json()
    assert (len(mine["farms"]), len(mine["yield_records"]), len(mine["contacts"])) == (1, 1, 1)
    assert not any(theirs[k] for k in theirs if k != "account")
    assert "password_hash" not in mine["account"]
    me = farmer.get("/api/session").json()["user"]["id"]
    assert admin.get("/api/my-data", headers={"X-View-As": me}).status_code == 403


def test_planning_says_when_a_source_is_down(client_for):
    farmer = client_for("farmer")
    farm = add_farm(farmer)
    for path in ("plan", "lifecycle?crop=corn", "prices"):
        assert farmer.get(f"/api/farms/{farm}/{path}").status_code == 502
    assert farmer.get(f"/api/farms/{farm}/lifecycle?crop=corn&seeded=1990-01-01").status_code == 422
    from fastapi.testclient import TestClient
    from main import app
    assert TestClient(app).get("/api/source-status").status_code == 200


def test_profit_plans_are_private_and_saving_again_replaces(client_for):
    admin, farmer = client_for("admin"), client_for("farmer")
    farm = add_farm(farmer)
    plan = {"year": 2027, "crop": "Canola", "area": 160, "area_unit": "ac", "yield_value": 40, "unit": "bu", "price": 15,
            "currency": "CAD", "costs": {"seed": 70, "rent": 90}}
    assert farmer.put(f"/api/farms/{farm}/budgets", json=plan).status_code == 200
    assert farmer.put(f"/api/farms/{farm}/budgets", json=plan | {"costs": {"seed": 80}}).status_code == 200
    rows = farmer.get(f"/api/farms/{farm}/budgets").json()
    assert [(r["crop"], r["costs"]) for r in rows] == [("canola", {"seed": 80})]
    assert admin.get(f"/api/farms/{farm}/budgets").json() == []
    assert admin.delete(f"/api/farms/{farm}/budgets/{rows[0]['id']}").status_code == 404
    assert len(farmer.get("/api/my-data").json()["budgets"]) == 1
    for bad in ({"costs": {}}, {"costs": {"seed": -1}}, {"costs": {"magic": 1}}, {"yield_value": 0}):
        assert farmer.put(f"/api/farms/{farm}/budgets", json=plan | bad).status_code == 422
    assert farmer.delete(f"/api/farms/{farm}/budgets/{rows[0]['id']}").status_code == 200
