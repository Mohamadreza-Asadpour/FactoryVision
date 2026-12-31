"""Inspection workflow API tests (uses the real classical-CV demo engine)."""
from __future__ import annotations

from io import BytesIO


def _upload(client, headers, jpeg: bytes, product: str = "flange-m8"):
    return client.post("/api/inspections/image", headers=headers,
                       files={"file": ("part.jpg", BytesIO(jpeg), "image/jpeg")},
                       data={"product_type_code": product})


def test_inspect_clean_part_passes(client, auth_headers, demo_images) -> None:
    res = _upload(client, auth_headers, demo_images["clean"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["result"] == "PASS"
    assert body["defect_count"] == 0
    assert body["engine"] == "classical-cv-demo"
    assert body["is_demo"] is True
    assert body["inspection_uid"]
    timings = body["timings_ms"]
    assert {"validate_ms", "preprocess_ms", "inference_ms"} <= set(timings)


def test_inspect_scratched_part_fails(client, auth_headers, demo_images) -> None:
    res = _upload(client, auth_headers, demo_images["scratched"])
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == "FAIL"
    assert body["defect_count"] >= 1
    classes = {d["class_name"] for d in body["detections"]}
    assert "surface_scratch" in classes
    for d in body["detections"]:
        assert d["engine"] == "classical-cv-demo"
        assert d["is_demo"] is True
        assert len(d["bbox"]) == 4


def test_critical_missing_component_fails(client, auth_headers, demo_images) -> None:
    res = _upload(client, auth_headers, demo_images["missing"])
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == "FAIL"
    classes = {d["class_name"] for d in body["detections"]}
    assert "missing_component" in classes


def test_unknown_product_type_404(client, auth_headers, demo_images) -> None:
    res = _upload(client, auth_headers, demo_images["clean"], product="ghost-type")
    assert res.status_code == 404


def test_corrupt_image_400(client, auth_headers) -> None:
    res = client.post("/api/inspections/image", headers=auth_headers,
                      files={"file": ("x.jpg", BytesIO(b"not-an-image"), "image/jpeg")})
    assert res.status_code == 400


def test_inspection_requires_operator_role(client, viewer_headers,
                                           demo_images) -> None:
    res = _upload(client, viewer_headers, demo_images["clean"])
    assert res.status_code == 403


def test_inspection_list_and_detail(client, auth_headers, demo_images) -> None:
    _upload(client, auth_headers, demo_images["clean"])
    listed = client.get("/api/inspections?page=1&page_size=5", headers=auth_headers)
    assert listed.status_code == 200
    page = listed.json()
    assert page["total"] >= 1
    assert len(page["items"]) >= 1

    uid = page["items"][0]["inspection_uid"]
    detail = client.get(f"/api/inspections/{uid}", headers=auth_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["inspection_uid"] == uid
    assert isinstance(body["defects"], list)


def test_inspection_list_filter_by_result(client, auth_headers) -> None:
    res = client.get("/api/inspections?result=FAIL", headers=auth_headers)
    assert res.status_code == 200
    assert all(item["result"] == "FAIL" for item in res.json()["items"])


def test_inspection_image_serving(client, auth_headers, demo_images) -> None:
    res = _upload(client, auth_headers, demo_images["scratched"])
    uid = res.json()["inspection_uid"]
    img = client.get(f"/api/inspections/{uid}/image/annotated", headers=auth_headers)
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/jpeg"
    assert len(img.content) > 1000


def test_simulated_frame_inspection(client, auth_headers) -> None:
    res = client.post("/api/camera/inspect-frame", headers=auth_headers,
                      data={"product_type_code": "flange-m8"})
    assert res.status_code == 200
    body = res.json()
    assert body["queued"] is True
    assert body["frame_id"]


def test_video_inspection(client, auth_headers) -> None:
    """Synthesize a small conveyor video and inspect sampled frames."""
    import cv2
    import numpy as np
    from ai.training.dataset_generator import PartProfile, render_part
    from random import Random

    profile = PartProfile()
    path = "/tmp/fv_test_video.mp4"
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 5, (640, 480))
    for i in range(6):
        img, _ = render_part(profile, ["surface_scratch"] if i % 2 else [],
                             Random(500 + i))
        writer.write(img)
    writer.release()

    with open(path, "rb") as fh:
        res = client.post("/api/inspections/video", headers=auth_headers,
                          files={"file": ("belt.mp4", fh, "video/mp4")},
                          data={"max_frames": "4"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["inspected"] >= 1
    assert body["passed"] + body["failed"] == body["inspected"]
