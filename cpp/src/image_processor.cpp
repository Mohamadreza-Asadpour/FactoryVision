#include "fv/image_processor.hpp"

#include <opencv2/imgproc.hpp>
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace fv {

QualityMetrics ImageProcessor::assess_quality(const cv::Mat& bgr) {
    QualityMetrics m;
    if (bgr.empty()) {
        m.reason = "empty frame";
        return m;
    }
    cv::Mat gray = (bgr.channels() == 1) ? bgr : to_grayscale(bgr);

    cv::Scalar mean, stddev;
    cv::meanStdDev(gray, mean, stddev);
    m.brightness = mean[0];
    m.contrast = stddev[0];

    // Sharpness: variance of the Laplacian - the standard single-shot blur metric.
    cv::Mat lap;
    cv::Laplacian(gray, lap, CV_64F);
    cv::Scalar lap_mean, lap_stddev;
    cv::meanStdDev(lap, lap_mean, lap_stddev, cv::noArray());
    m.sharpness = lap_stddev[0] * lap_stddev[0];

    m.valid = true;
    if (m.brightness < 5.0)  { m.valid = false; m.reason = "frame is black (sensor/lens fault)"; }
    return m;
}

cv::Mat ImageProcessor::to_grayscale(const cv::Mat& src) {
    CV_Assert(!src.empty());
    if (src.channels() == 1) return src.clone();
    cv::Mat gray;
    cv::cvtColor(src, gray, cv::COLOR_BGR2GRAY);
    return gray;
}

cv::Mat ImageProcessor::gaussian_blur(const cv::Mat& src, int ksize, double sigma) {
    CV_Assert(!src.empty());
    if (ksize < 1) ksize = 1;
    if (ksize % 2 == 0) ksize += 1;
    cv::Mat dst;
    cv::GaussianBlur(src, dst, cv::Size(ksize, ksize), sigma);
    return dst;
}

cv::Mat ImageProcessor::median_blur(const cv::Mat& src, int ksize) {
    CV_Assert(!src.empty());
    if (ksize < 3) ksize = 3;
    if (ksize % 2 == 0) ksize += 1;
    cv::Mat dst;
    cv::medianBlur(src, dst, ksize);
    return dst;
}

cv::Mat ImageProcessor::resize(const cv::Mat& src, int width, int height, int interpolation) {
    CV_Assert(!src.empty());
    CV_Assert(width > 0 && height > 0);
    cv::Mat dst;
    cv::resize(src, dst, cv::Size(width, height), 0, 0, interpolation);
    return dst;
}

cv::Mat ImageProcessor::resize_max_edge(const cv::Mat& src, int max_edge) {
    CV_Assert(!src.empty());
    CV_Assert(max_edge > 0);
    const int long_edge = std::max(src.cols, src.rows);
    if (long_edge <= max_edge) return src.clone();
    const double scale = static_cast<double>(max_edge) / long_edge;
    cv::Mat dst;
    cv::resize(src, dst, cv::Size(), scale, scale, cv::INTER_AREA);
    return dst;
}

cv::Mat ImageProcessor::normalize(const cv::Mat& src) {
    CV_Assert(!src.empty());
    cv::Mat f;
    src.convertTo(f, CV_32F, 1.0 / 255.0);
    return f;
}

cv::Mat ImageProcessor::clahe(const cv::Mat& src, double clip_limit, int tile_grid) {
    CV_Assert(!src.empty());
    cv::Mat gray = (src.channels() == 1) ? src : to_grayscale(src);
    auto engine = cv::createCLAHE(clip_limit, cv::Size(tile_grid, tile_grid));
    cv::Mat dst;
    engine->apply(gray, dst);
    return dst;
}

cv::Mat ImageProcessor::canny(const cv::Mat& gray, double low, double high, bool l2_gradient) {
    CV_Assert(!gray.empty());
    cv::Mat g = (gray.channels() == 1) ? gray : to_grayscale(gray);
    cv::Mat edges;
    cv::Canny(g, edges, low, high, 3, l2_gradient);
    return edges;
}

cv::Mat ImageProcessor::morphology(const cv::Mat& src, int op, int ksize, int iterations) {
    CV_Assert(!src.empty());
    CV_Assert(ksize >= 1 && iterations >= 1);
    const cv::Mat kernel = cv::getStructuringElement(
        cv::MORPH_ELLIPSE, cv::Size(ksize, ksize));
    cv::Mat dst;
    cv::morphologyEx(src, dst, op, kernel, cv::Point(-1, -1), iterations);
    return dst;
}

cv::Mat ImageProcessor::threshold_otsu(const cv::Mat& gray) {
    CV_Assert(!gray.empty());
    cv::Mat g = (gray.channels() == 1) ? gray : to_grayscale(gray);
    cv::Mat dst;
    cv::threshold(g, dst, 0, 255, cv::THRESH_BINARY | cv::THRESH_OTSU);
    return dst;
}

cv::Mat ImageProcessor::threshold(const cv::Mat& gray, double thresh) {
    CV_Assert(!gray.empty());
    cv::Mat g = (gray.channels() == 1) ? gray : to_grayscale(gray);
    cv::Mat dst;
    cv::threshold(g, dst, thresh, 255, cv::THRESH_BINARY);
    return dst;
}

cv::Mat ImageProcessor::bilateral(const cv::Mat& src, int d, double sigma_color, double sigma_space) {
    CV_Assert(!src.empty());
    cv::Mat dst;
    cv::bilateralFilter(src, dst, d, sigma_color, sigma_space);
    return dst;
}

cv::Mat ImageProcessor::sharpen(const cv::Mat& src, double amount) {
    CV_Assert(!src.empty());
    cv::Mat blurred = gaussian_blur(src, 5, 1.2);
    cv::Mat dst;
    cv::addWeighted(src, 1.0 + amount, blurred, -amount, 0, dst);
    return dst;
}

std::string ImageProcessor::version() { return "factoryvision-core/1.0.0 (C++17)"; }

}  // namespace fv
