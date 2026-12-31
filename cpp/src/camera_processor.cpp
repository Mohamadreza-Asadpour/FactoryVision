#include "fv/camera_processor.hpp"
#include "fv/defect_preprocessor.hpp"

#include <chrono>

namespace fv {

CameraProcessor::CameraProcessor(const QualityGate& gate) : gate_(gate) {}

QualityMetrics CameraProcessor::validate(const cv::Mat& bgr) const {
    QualityMetrics m = ImageProcessor::assess_quality(bgr);
    if (!m.valid) return m;

    if (bgr.cols < gate_.min_width || bgr.rows < gate_.min_height) {
        m.valid = false;
        m.reason = "frame below minimum resolution";
        return m;
    }
    if (m.brightness < gate_.min_brightness) {
        m.valid = false;
        m.reason = "underexposed frame (brightness " + std::to_string(m.brightness) + ")";
        return m;
    }
    if (m.brightness > gate_.max_brightness) {
        m.valid = false;
        m.reason = "overexposed frame (brightness " + std::to_string(m.brightness) + ")";
        return m;
    }
    if (m.contrast < gate_.min_contrast) {
        m.valid = false;
        m.reason = "low contrast frame";
        return m;
    }
    if (m.sharpness < gate_.min_sharpness) {
        m.valid = false;
        m.reason = "blurred frame (laplacian variance " + std::to_string(m.sharpness) + ")";
    }
    return m;
}

FrameIntake CameraProcessor::process_frame(const cv::Mat& bgr, const std::string& source) {
    const auto t0 = SteadyClock::now();
    FrameIntake intake;
    intake.source = source;

    QualityMetrics gate = validate(bgr);
    intake.quality = gate;
    if (!gate.valid) {
        const auto t1 = SteadyClock::now();
        intake.elapsed_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        return intake;  // rejected: no frame id is issued
    }

    intake.frame_id = buffer_.push(bgr, source);
    intake.accepted = true;
    intake.preprocessed = DefectPreprocessor::enhance(bgr);
    const auto t1 = SteadyClock::now();
    intake.elapsed_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    return intake;
}

std::uint64_t CameraProcessor::submit(const cv::Mat& bgr, const std::string& source) {
    const QualityMetrics gate = validate(bgr);
    if (!gate.valid) return 0;
    return buffer_.push(bgr, source);
}

bool CameraProcessor::consume_frame(FrameRecord& out, int timeout_ms) {
    return buffer_.pop_latest(out, timeout_ms);
}

}  // namespace fv
