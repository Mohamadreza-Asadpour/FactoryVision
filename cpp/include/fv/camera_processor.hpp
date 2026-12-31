// FactoryVision Core - camera processor interface.
// Frame intake pipeline: validation -> quality gating -> preprocessing chain.
// This is the first stage of the inspection workflow and the module that owns
// the association between frame ids and processed payloads.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.
#pragma once

#include <opencv2/core.hpp>
#include <cstdint>
#include <string>
#include "fv/image_processor.hpp"
#include "fv/frame_buffer.hpp"

namespace fv {

/// Outcome of the camera intake stage for one frame.
struct FrameIntake {
    std::uint64_t   frame_id{0};
    bool            accepted{false};
    QualityMetrics  quality;
    cv::Mat         preprocessed;    ///< enhanced BGR image (empty when rejected)
    double          elapsed_ms{0.0}; ///< intake processing duration
    std::string     source;
};

/// Configurable quality gate thresholds.
struct QualityGate {
    int    min_width{32};
    int    min_height{32};
    double min_brightness{30.0};   ///< reject too-dark frames (lens cap / power loss)
    double max_brightness{245.0};  ///< reject blown-out frames
    double min_contrast{8.0};
    double min_sharpness{15.0};    ///< reject blurred frames (motion / focus loss)
};

/// Camera intake processor. Stateful only through its FrameBuffer; the processing
/// functions themselves are re-entrant and thread-safe.
class CameraProcessor {
public:
    explicit CameraProcessor(const QualityGate& gate = QualityGate{});

    /// Validate + assess a raw frame without preprocessing.
    QualityMetrics validate(const cv::Mat& bgr) const;

    /// Full intake pipeline: validate, assign id, enhance, measure timings.
    FrameIntake process_frame(const cv::Mat& bgr, const std::string& source = "camera");

    /// Push a raw frame into the internal buffer after validation.
    /// \return frame id (0 when the frame was rejected).
    std::uint64_t submit(const cv::Mat& bgr, const std::string& source = "camera");

    /// Fetch the newest buffered frame (drops it from the buffer).
    bool consume_frame(FrameRecord& out, int timeout_ms);

    FrameBuffer& buffer() { return buffer_; }
    const QualityGate& gate() const { return gate_; }
    void set_gate(const QualityGate& gate) { gate_ = gate; }

private:
    QualityGate gate_;
    FrameBuffer buffer_;
};

}  // namespace fv
