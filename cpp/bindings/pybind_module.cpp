// FactoryVision Core - Python bindings (pybind11).
//
// Boundary rules:
//  * numpy uint8 HxW / HxWx3 arrays are wrapped as cv::Mat headers (zero copy in).
//  * exactly one copy happens when returning an image to Python.
//  * GIL is released around every OpenCV call.
//  * results cross the boundary as plain dicts / arrays, never JSON strings.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.

#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>

#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <chrono>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

#include "fv/camera_processor.hpp"
#include "fv/defect_preprocessor.hpp"
#include "fv/frame_buffer.hpp"
#include "fv/geometry_engine.hpp"
#include "fv/image_processor.hpp"
#include "fv/thread_pool.hpp"

namespace py = pybind11;
using namespace fv;

namespace {

// ---- numpy <-> cv::Mat boundary helpers -----------------------------------

cv::Mat np_to_mat(const py::array_t<uint8_t, py::array::c_style | py::array::forcecast>& arr) {
    if (arr.ndim() < 2)
        throw std::invalid_argument("expected a HxW or HxWx3 uint8 numpy array");
    const int rows = static_cast<int>(arr.shape(0));
    const int cols = static_cast<int>(arr.shape(1));
    int type = CV_8UC1;
    if (arr.ndim() == 3) {
        if (arr.shape(2) == 3) type = CV_8UC3;
        else if (arr.shape(2) == 4) type = CV_8UC4;
        else throw std::invalid_argument("unsupported channel count (use 3 or 4)");
    }
    py::buffer_info info = arr.request();
    return cv::Mat(rows, cols, type, info.ptr);  // zero-copy view of numpy memory
}

py::array_t<uint8_t> mat_to_np(const cv::Mat& m) {
    if (m.empty()) throw std::invalid_argument("empty cv::Mat result");
    std::vector<py::ssize_t> shape;
    if (m.channels() == 1) shape = {m.rows, m.cols};
    else shape = {m.rows, m.cols, m.channels()};
    py::array_t<uint8_t> out(shape);
    {
        py::buffer_info info = out.request();
        cv::Mat dst(m.rows, m.cols, m.type(), info.ptr);
        m.copyTo(dst);  // the single boundary copy
    }
    return out;
}

py::dict quality_to_dict(const QualityMetrics& q) {
    py::dict d;
    d["brightness"] = q.brightness;
    d["contrast"] = q.contrast;
    d["sharpness"] = q.sharpness;
    d["valid"] = q.valid;
    d["reason"] = q.reason;
    return d;
}

py::dict contour_to_dict(const ContourFeatures& f) {
    py::dict d;
    d["area"] = f.area;
    d["perimeter"] = f.perimeter;
    d["bbox"] = py::make_tuple(f.bbox.x, f.bbox.y, f.bbox.width, f.bbox.height);
    d["centroid"] = py::make_tuple(f.centroid.x, f.centroid.y);
    d["aspect_ratio"] = f.aspect_ratio;
    d["circularity"] = f.circularity;
    d["extent"] = f.extent;
    d["solidity"] = f.solidity;
    d["rotation_deg"] = f.rotation_deg;
    d["rect_width"] = f.rect_width;
    d["rect_height"] = f.rect_height;
    py::list pts;
    for (const auto& p : f.points) pts.append(py::make_tuple(p.x, p.y));
    d["polygon"] = pts;
    return d;
}

py::dict dimension_to_dict(const DimensionResult& r) {
    py::dict d;
    d["width_mm"] = r.width_mm;
    d["height_mm"] = r.height_mm;
    d["rotation_deg"] = r.rotation_deg;
    d["circularity"] = r.circularity;
    d["width_tolerance_mm"] = r.width_tolerance_mm;
    d["height_tolerance_mm"] = r.height_tolerance_mm;
    d["within_tolerance"] = r.within_tolerance;
    d["notes"] = r.notes;
    return d;
}

std::vector<cv::Point> seq_to_contour(const py::sequence& seq) {
    std::vector<cv::Point> pts;
    pts.reserve(seq.size());
    for (auto item : seq) {
        const py::sequence pair(item.cast<py::sequence>());
        if (pair.size() != 2) throw std::invalid_argument("contour points must be (x, y)");
        pts.emplace_back(pair[0].cast<int>(), pair[1].cast<int>());
    }
    return pts;
}

std::vector<cv::Point2f> seq_to_points2f(const py::sequence& seq) {
    std::vector<cv::Point2f> pts;
    pts.reserve(seq.size());
    for (auto item : seq) {
        const py::sequence pair(item.cast<py::sequence>());
        if (pair.size() != 2) throw std::invalid_argument("points must be (x, y)");
        pts.emplace_back(pair[0].cast<float>(), pair[1].cast<float>());
    }
    return pts;
}

py::dict frame_record_to_dict(const FrameRecord& rec) {
    py::dict d;
    d["frame_id"] = rec.frame_id;
    d["image"] = mat_to_np(rec.image);
    d["received_at"] = static_cast<double>(
        std::chrono::duration_cast<std::chrono::duration<double>>(
            rec.received_at.time_since_epoch()).count());
    d["source"] = rec.source;
    return d;
}

py::dict gate_to_dict(const QualityGate& g) {
    py::dict d;
    d["min_width"] = g.min_width;
    d["min_height"] = g.min_height;
    d["min_brightness"] = g.min_brightness;
    d["max_brightness"] = g.max_brightness;
    d["min_contrast"] = g.min_contrast;
    d["min_sharpness"] = g.min_sharpness;
    return d;
}

QualityGate dict_to_gate(const py::kwargs& kwargs) {
    QualityGate g;
    if (kwargs.contains("min_width")) g.min_width = kwargs["min_width"].cast<int>();
    if (kwargs.contains("min_height")) g.min_height = kwargs["min_height"].cast<int>();
    if (kwargs.contains("min_brightness")) g.min_brightness = kwargs["min_brightness"].cast<double>();
    if (kwargs.contains("max_brightness")) g.max_brightness = kwargs["max_brightness"].cast<double>();
    if (kwargs.contains("min_contrast")) g.min_contrast = kwargs["min_contrast"].cast<double>();
    if (kwargs.contains("min_sharpness")) g.min_sharpness = kwargs["min_sharpness"].cast<double>();
    return g;
}

}  // namespace

// ---- module ----------------------------------------------------------------

PYBIND11_MODULE(factoryvision_core, m) {
    m.doc() = "FactoryVision Core - high-performance C++ image processing engine "
              "for industrial quality inspection (C++17 / OpenCV / pybind11).";

    m.attr("__version__") = "1.0.0";

    m.def("opencv_version", [] { return CV_VERSION; });
    m.def("build_info", [] {
        py::dict d;
        d["core"] = ImageProcessor::version();
        d["opencv"] = CV_VERSION;
        d["cxx_standard"] = 17;
        d["boundary"] = "BGR HxWx3 uint8 numpy, zero-copy in, single-copy out";
        return d;
    });

    // ---- ImageProcessor ----
    py::class_<ImageProcessor>(m, "ImageProcessor")
        .def_static("assess_quality", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            QualityMetrics q;
            { py::gil_scoped_release nogil; q = ImageProcessor::assess_quality(src); }
            return quality_to_dict(q);
        })
        .def_static("to_grayscale", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::to_grayscale(src); }
            return mat_to_np(out);
        })
        .def_static("gaussian_blur", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        int ksize, double sigma) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::gaussian_blur(src, ksize, sigma); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("ksize") = 5, py::arg("sigma") = 1.5)
        .def_static("median_blur", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, int ksize) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::median_blur(src, ksize); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("ksize") = 5)
        .def_static("resize", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        int width, int height, int interpolation) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::resize(src, width, height, interpolation); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("width"), py::arg("height"),
           py::arg("interpolation") = static_cast<int>(cv::INTER_LINEAR))
        .def_static("resize_max_edge", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, int max_edge) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::resize_max_edge(src, max_edge); }
            return mat_to_np(out);
        })
        .def_static("normalize", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::normalize(src); }
            // float32 result needs its own conversion
            py::array_t<float> f({out.rows, out.cols});
            { py::buffer_info info = f.request();
              memcpy(info.ptr, out.ptr<float>(), sizeof(float) * out.rows * out.cols); }
            return f;
        })
        .def_static("clahe", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        double clip_limit, int tile_grid) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::clahe(src, clip_limit, tile_grid); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("clip_limit") = 2.5, py::arg("tile_grid") = 8)
        .def_static("canny", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        double low, double high, bool l2) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::canny(src, low, high, l2); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("low") = 50, py::arg("high") = 150, py::arg("l2_gradient") = true)
        .def_static("morphology", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        int op, int ksize, int iterations) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::morphology(src, op, ksize, iterations); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("op") = 2, py::arg("ksize") = 5, py::arg("iterations") = 1)
        .def_static("threshold_otsu", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::threshold_otsu(src); }
            return mat_to_np(out);
        })
        .def_static("threshold", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, double thresh) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::threshold(src, thresh); }
            return mat_to_np(out);
        })
        .def_static("bilateral", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        int d, double sigma_color, double sigma_space) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::bilateral(src, d, sigma_color, sigma_space); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("d") = 9, py::arg("sigma_color") = 75, py::arg("sigma_space") = 75)
        .def_static("sharpen", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, double amount) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = ImageProcessor::sharpen(src, amount); }
            return mat_to_np(out);
        });

    // ---- ContourAnalyzer ----
    py::class_<ContourAnalyzer>(m, "ContourAnalyzer")
        .def_static("find_contours", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            std::vector<std::vector<cv::Point>> contours;
            { py::gil_scoped_release nogil; contours = ContourAnalyzer::find_contours(src); }
            py::list out;
            for (const auto& c : contours) {
                py::list pts;
                for (const auto& p : c) pts.append(py::make_tuple(p.x, p.y));
                out.append(pts);
            }
            return out;
        })
        .def_static("find_holes", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            std::vector<std::vector<cv::Point>> holes;
            { py::gil_scoped_release nogil; holes = ContourAnalyzer::find_holes(src); }
            py::list out;
            for (const auto& h : holes) {
                py::list pts;
                for (const auto& p : h) pts.append(py::make_tuple(p.x, p.y));
                out.append(pts);
            }
            return out;
        })
        .def_static("describe", [](const py::sequence& contour) {
            auto pts = seq_to_contour(contour);
            ContourFeatures f;
            { py::gil_scoped_release nogil; f = ContourAnalyzer::describe(pts); }
            return contour_to_dict(f);
        });

    // ---- GeometryEngine ----
    py::class_<GeometryEngine>(m, "GeometryEngine")
        .def(py::init([](double px_per_mm) {
            py::gil_scoped_release nogil;
            return std::make_unique<GeometryEngine>(px_per_mm);
        }), py::arg("pixels_per_mm"))
        .def_static("from_reference", [](double ref_mm, double measured_px) {
            py::gil_scoped_release nogil;
            return GeometryEngine::from_reference(ref_mm, measured_px);
        }, py::arg("reference_width_mm"), py::arg("measured_width_px"))
        .def_property_readonly("pixels_per_mm", &GeometryEngine::pixels_per_mm)
        .def("measure_dimensions", [](const GeometryEngine& self,
                                      const py::sequence& contour,
                                      double width_tol, double height_tol,
                                      double expected_w, double expected_h) {
            auto pts = seq_to_contour(contour);
            DimensionResult r;
            { py::gil_scoped_release nogil; r = self.measure_dimensions(pts, width_tol, height_tol, expected_w, expected_h); }
            return dimension_to_dict(r);
        }, py::arg("contour"), py::arg("width_tolerance_mm") = 0.5,
           py::arg("height_tolerance_mm") = 0.5,
           py::arg("expected_width_mm") = 0.0,
           py::arg("expected_height_mm") = 0.0)
        .def_static("analyze_part", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            ContourFeatures f;
            { py::gil_scoped_release nogil; f = GeometryEngine::analyze_part(src); }
            return contour_to_dict(f);
        })
        .def_static("perspective_correct", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        const py::sequence& src_points, int out_w, int out_h) {
            cv::Mat src = np_to_mat(arr);
            auto pts = seq_to_points2f(src_points);
            cv::Mat out;
            { py::gil_scoped_release nogil; out = GeometryEngine::perspective_correct(src, pts, out_w, out_h); }
            return mat_to_np(out);
        })
        .def_static("estimate_rotation", [](const py::sequence& contour) {
            auto pts = seq_to_contour(contour);
            double angle;
            { py::gil_scoped_release nogil; angle = GeometryEngine::estimate_rotation(pts); }
            return angle;
        });

    // ---- DefectPreprocessor ----
    py::class_<DefectPreprocessor>(m, "DefectPreprocessor")
        .def_static("denoise", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        const std::string& mode) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::denoise(src, mode); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("mode") = "bilateral")
        .def_static("top_hat", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, int ksize) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::top_hat(src, ksize); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("ksize") = 15)
        .def_static("bottom_hat", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, int ksize) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::bottom_hat(src, ksize); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("ksize") = 15)
        .def_static("background_model", [](const std::vector<py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>>& arrays) {
            std::vector<cv::Mat> refs;
            refs.reserve(arrays.size());
            for (const auto& a : arrays) refs.push_back(np_to_mat(a));
            cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::background_model(refs); }
            return mat_to_np(out);
        })
        .def_static("difference_mask", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& bg,
                        int threshold_value) {
            cv::Mat src = np_to_mat(arr), background = np_to_mat(bg); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::difference_mask(src, background, threshold_value); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("background"), py::arg("threshold_value") = 18)
        .def_static("extract_roi", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr,
                        int x, int y, int w, int h) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::extract_roi(src, cv::Rect(x, y, w, h)); }
            return mat_to_np(out);
        })
        .def_static("enhance", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr, double clip_limit) {
            cv::Mat src = np_to_mat(arr); cv::Mat out;
            { py::gil_scoped_release nogil; out = DefectPreprocessor::enhance(src, clip_limit); }
            return mat_to_np(out);
        }, py::arg("image"), py::arg("clip_limit") = 2.5)
        .def_static("channel_stats", [](const py::array_t<uint8_t,
                        py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            DefectPreprocessor::ChannelStats s;
            { py::gil_scoped_release nogil; s = DefectPreprocessor::channel_stats(src); }
            py::dict d;
            d["mean"] = py::make_tuple(s.mean[0], s.mean[1], s.mean[2]);
            d["stddev"] = py::make_tuple(s.stddev[0], s.stddev[1], s.stddev[2]);
            return d;
        });

    // ---- FrameBuffer ----
    py::class_<FrameBuffer>(m, "FrameBuffer")
        .def(py::init([](std::size_t capacity) {
            py::gil_scoped_release nogil;
            return std::make_unique<FrameBuffer>(capacity);
        }), py::arg("capacity") = 8)
        .def("push", [](FrameBuffer& self, const py::array_t<uint8_t,
                py::array::c_style | py::array::forcecast>& arr, const std::string& source) {
            cv::Mat src = np_to_mat(arr);
            std::uint64_t id;
            { py::gil_scoped_release nogil; id = self.push(src, source); }
            return id;
        }, py::arg("image"), py::arg("source") = "camera")
        .def("pop_latest", [](FrameBuffer& self, int timeout_ms) -> py::object {
            FrameRecord rec;
            bool ok;
            { py::gil_scoped_release nogil; ok = self.pop_latest(rec, timeout_ms); }
            if (!ok) return py::none();
            return frame_record_to_dict(rec);
        }, py::arg("timeout_ms") = 1000)
        .def("try_pop", [](FrameBuffer& self) -> py::object {
            FrameRecord rec;
            bool ok;
            { py::gil_scoped_release nogil; ok = self.try_pop(rec); }
            if (!ok) return py::none();
            return frame_record_to_dict(rec);
        })
        .def("size", [](FrameBuffer& self) { py::gil_scoped_release nogil; return self.size(); })
        .def("dropped_count", &FrameBuffer::dropped_count)
        .def("pushed_count", &FrameBuffer::pushed_count)
        .def("clear", [](FrameBuffer& self) { py::gil_scoped_release nogil; self.clear(); });

    // ---- CameraProcessor ----
    py::class_<CameraProcessor>(m, "CameraProcessor")
        .def(py::init([](py::kwargs kwargs) {
            auto gate = dict_to_gate(kwargs);
            py::gil_scoped_release nogil;
            return std::make_unique<CameraProcessor>(gate);
        }), "Quality gate thresholds can be passed as keyword arguments.")
        .def("validate", [](CameraProcessor& self, const py::array_t<uint8_t,
                py::array::c_style | py::array::forcecast>& arr) {
            cv::Mat src = np_to_mat(arr);
            QualityMetrics q;
            { py::gil_scoped_release nogil; q = self.validate(src); }
            return quality_to_dict(q);
        })
        .def("process_frame", [](CameraProcessor& self, const py::array_t<uint8_t,
                py::array::c_style | py::array::forcecast>& arr, const std::string& source) {
            cv::Mat src = np_to_mat(arr);
            FrameIntake intake;
            { py::gil_scoped_release nogil; intake = self.process_frame(src, source); }
            py::dict d;
            d["frame_id"] = intake.frame_id;
            d["accepted"] = intake.accepted;
            d["quality"] = quality_to_dict(intake.quality);
            d["preprocessed"] = intake.preprocessed.empty()
                ? py::none() : py::object(mat_to_np(intake.preprocessed));
            d["elapsed_ms"] = intake.elapsed_ms;
            d["source"] = intake.source;
            return d;
        }, py::arg("image"), py::arg("source") = "camera")
        .def("submit", [](CameraProcessor& self, const py::array_t<uint8_t,
                py::array::c_style | py::array::forcecast>& arr, const std::string& source) {
            cv::Mat src = np_to_mat(arr);
            std::uint64_t id;
            { py::gil_scoped_release nogil; id = self.submit(src, source); }
            return id;
        })
        .def("consume_frame", [](CameraProcessor& self, int timeout_ms) -> py::object {
            FrameRecord rec;
            bool ok;
            { py::gil_scoped_release nogil; ok = self.consume_frame(rec, timeout_ms); }
            if (!ok) return py::none();
            return frame_record_to_dict(rec);
        }, py::arg("timeout_ms") = 1000)
        .def("set_gate", [](CameraProcessor& self, py::kwargs kwargs) {
            self.set_gate(dict_to_gate(kwargs));
        })
        .def("gate", [](const CameraProcessor& self) { return gate_to_dict(self.gate()); })
        .def("buffer_size", [](CameraProcessor& self) { py::gil_scoped_release nogil; return self.buffer().size(); })
        .def("buffer_dropped", [](CameraProcessor& self) { return self.buffer().dropped_count(); });

    // ---- parallel batch processing (ThreadPool demonstration) ----
    m.def("parallel_enhance", [](const std::vector<py::array_t<uint8_t,
                py::array::c_style | py::array::forcecast>>& arrays,
                double clip_limit, int workers) {
        std::vector<cv::Mat> srcs;
        srcs.reserve(arrays.size());
        for (const auto& a : arrays) srcs.push_back(np_to_mat(a));
        std::vector<cv::Mat> outs(srcs.size());
        {
            py::gil_scoped_release nogil;
            ThreadPool pool(workers > 0 ? static_cast<std::size_t>(workers) : 0);
            std::vector<std::future<void>> futures;
            futures.reserve(srcs.size());
            for (std::size_t i = 0; i < srcs.size(); ++i) {
                futures.push_back(pool.submit([&srcs, &outs, i, clip_limit] {
                    outs[i] = DefectPreprocessor::enhance(srcs[i], clip_limit);
                }));
            }
            for (auto& f : futures) f.get();
        }
        py::list out;
        for (const auto& o : outs) out.append(mat_to_np(o));
        return out;
    }, py::arg("images"), py::arg("clip_limit") = 2.5, py::arg("workers") = 0,
       "Parallel batch enhancement across a C++ thread pool.");
}
