// FactoryVision Core - image processor interface.
// High-performance image preprocessing primitives used by the inspection pipeline.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.
#pragma once

#include <opencv2/core.hpp>
#include <cstdint>
#include <string>

namespace fv {

/// Quantitative frame-quality assessment used for camera gating.
struct QualityMetrics {
    double brightness{0.0};   ///< mean pixel intensity 0..255
    double contrast{0.0};     ///< pixel standard deviation 0..255
    double sharpness{0.0};    ///< variance of Laplacian (blur indicator, higher = sharper)
    bool   valid{false};      ///< overall gate result
    std::string reason;       ///< empty when valid, human-readable rejection cause otherwise
};

/// Stateless preprocessing primitives. All functions are thread-safe and
/// allocate their outputs independently of their inputs.
class ImageProcessor {
public:
    /// Compute quality metrics (brightness / contrast / Laplacian variance).
    static QualityMetrics assess_quality(const cv::Mat& bgr);

    /// Convert BGR/gray -> grayscale (8-bit single channel).
    static cv::Mat to_grayscale(const cv::Mat& src);

    /// Gaussian smoothing. ksize must be odd and >= 1.
    static cv::Mat gaussian_blur(const cv::Mat& src, int ksize, double sigma);

    /// Median filtering (strong impulse-noise suppression).
    static cv::Mat median_blur(const cv::Mat& src, int ksize);

    /// Resize with an OpenCV interpolation code (INTER_NEAREST/LINEAR/AREA/CUBIC).
    static cv::Mat resize(const cv::Mat& src, int width, int height, int interpolation);

    /// Resize keeping aspect ratio so the long edge equals `max_edge`.
    static cv::Mat resize_max_edge(const cv::Mat& src, int max_edge);

    /// Normalize to float32 [0,1].
    static cv::Mat normalize(const cv::Mat& src);

    /// Contrast-limited adaptive histogram equalization (grayscale input).
    static cv::Mat clahe(const cv::Mat& src, double clip_limit, int tile_grid);

    /// Canny edge map.
    static cv::Mat canny(const cv::Mat& gray, double low, double high, bool l2_gradient = true);

    /// Morphological operation. op: 0=erode 1=dilate 2=open 3=close 4=gradient 5=tophat 6=blackhat.
    static cv::Mat morphology(const cv::Mat& src, int op, int ksize, int iterations);

    /// Otsu threshold of a grayscale image (returns 8-bit binary mask).
    static cv::Mat threshold_otsu(const cv::Mat& gray);

    /// Fixed-level threshold: dst = (gray > thresh) ? 255 : 0.
    static cv::Mat threshold(const cv::Mat& gray, double thresh);

    /// Bilateral filter - edge-preserving denoise for defect surfaces.
    static cv::Mat bilateral(const cv::Mat& src, int d, double sigma_color, double sigma_space);

    /// Unsharp-mask style sharpening used before fine defect analysis.
    static cv::Mat sharpen(const cv::Mat& src, double amount);

    /// Library / build metadata for runtime diagnostics.
    static std::string version();
};

}  // namespace fv
