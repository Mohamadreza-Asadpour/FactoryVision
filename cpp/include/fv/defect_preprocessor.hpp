// FactoryVision Core - defect-oriented preprocessing.
// Operators specifically chosen to make surface defects (scratches, cracks,
// contamination, coating faults) separable by downstream analysis.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.
#pragma once

#include <opencv2/core.hpp>
#include <string>
#include <vector>

namespace fv {

class DefectPreprocessor {
public:
    /// Denoise modes: "gaussian", "median", "bilateral".
    static cv::Mat denoise(const cv::Mat& src, const std::string& mode);

    /// White top-hat: isolates bright structures smaller than the kernel
    /// (bright scratches, dust, highlights).
    static cv::Mat top_hat(const cv::Mat& gray, int ksize);

    /// Black top-hat (bottom-hat): isolates dark structures smaller than the
    /// kernel (dark scratches, cracks, pores).
    static cv::Mat bottom_hat(const cv::Mat& gray, int ksize);

    /// Build a background model as the per-pixel median of reference images
    /// (classic robust technique for texture-normal surfaces).
    static cv::Mat background_model(const std::vector<cv::Mat>& references);

    /// Absolute difference against a background model with thresholding.
    /// Returns a binary mask of anomalous pixels.
    static cv::Mat difference_mask(const cv::Mat& gray, const cv::Mat& background,
                                   int threshold_value);

    /// Extract an ROI sub-image with bounds clamping.
    static cv::Mat extract_roi(const cv::Mat& src, const cv::Rect& roi);

    /// Standard enhancement chain for defect visibility:
    /// grayscale -> CLAHE -> edge-preserving denoise.
    static cv::Mat enhance(const cv::Mat& bgr, double clip_limit = 2.5);

    /// Per-channel statistics (mean/stddev per BGR channel) inside a mask;
    /// used by coating-defect checks. Mask must be 8-bit single channel,
    /// same size as src (empty mask = full image).
    struct ChannelStats {
        double mean[3]{0, 0, 0};
        double stddev[3]{0, 0, 0};
    };
    static ChannelStats channel_stats(const cv::Mat& bgr, const cv::Mat& mask = cv::Mat());
};

}  // namespace fv
