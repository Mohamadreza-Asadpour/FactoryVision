#include "fv/defect_preprocessor.hpp"
#include "fv/image_processor.hpp"

#include <opencv2/imgproc.hpp>
#include <algorithm>
#include <stdexcept>

namespace fv {

cv::Mat DefectPreprocessor::denoise(const cv::Mat& src, const std::string& mode) {
    CV_Assert(!src.empty());
    if (mode == "gaussian") return ImageProcessor::gaussian_blur(src, 5, 1.5);
    if (mode == "median") return ImageProcessor::median_blur(src, 5);
    if (mode == "bilateral") return ImageProcessor::bilateral(src, 9, 75, 75);
    throw std::invalid_argument("unknown denoise mode: " + mode);
}

cv::Mat DefectPreprocessor::top_hat(const cv::Mat& gray, int ksize) {
    CV_Assert(!gray.empty());
    if (ksize < 3) ksize = 3;
    if (ksize % 2 == 0) ksize += 1;
    const cv::Mat kernel = cv::getStructuringElement(cv::MORPH_ELLIPSE,
                                                     cv::Size(ksize, ksize));
    cv::Mat dst;
    cv::morphologyEx(gray, dst, cv::MORPH_TOPHAT, kernel);
    return dst;
}

cv::Mat DefectPreprocessor::bottom_hat(const cv::Mat& gray, int ksize) {
    CV_Assert(!gray.empty());
    if (ksize < 3) ksize = 3;
    if (ksize % 2 == 0) ksize += 1;
    const cv::Mat kernel = cv::getStructuringElement(cv::MORPH_ELLIPSE,
                                                     cv::Size(ksize, ksize));
    cv::Mat dst;
    cv::morphologyEx(gray, dst, cv::MORPH_BLACKHAT, kernel);
    return dst;
}

cv::Mat DefectPreprocessor::background_model(const std::vector<cv::Mat>& references) {
    if (references.empty()) throw std::invalid_argument("background_model needs >=1 reference");
    for (const auto& ref : references)
        CV_Assert(ref.size() == references.front().size() && !ref.empty());

    if (references.size() == 1) return references[0].clone();

    // Per-pixel median across references: robust against moving highlights and
    // transient objects. Color inputs are collapsed to grayscale first because
    // texture models operate on intensity.
    const int rows = references[0].rows;
    const int cols = references[0].cols;
    const std::size_t n = references.size();
    std::vector<cv::Mat> grays;
    grays.reserve(n);
    for (const auto& ref : references)
        grays.push_back(ImageProcessor::to_grayscale(ref));

    cv::Mat median(rows, cols, CV_8UC1);
    std::vector<uchar> samples;
    samples.reserve(n);
    for (int r = 0; r < rows; ++r) {
        for (int c = 0; c < cols; ++c) {
            samples.clear();
            for (const auto& g : grays) samples.push_back(g.at<uchar>(r, c));
            std::nth_element(samples.begin(), samples.begin() + samples.size() / 2,
                             samples.end());
            median.at<uchar>(r, c) = samples[samples.size() / 2];
        }
    }
    return median;
}

cv::Mat DefectPreprocessor::difference_mask(const cv::Mat& gray, const cv::Mat& background,
                                            int threshold_value) {
    CV_Assert(!gray.empty() && !background.empty());
    CV_Assert(gray.size() == background.size());
    cv::Mat diff;
    cv::absdiff(gray, background, diff);
    cv::Mat mask;
    cv::threshold(diff, mask, threshold_value, 255, cv::THRESH_BINARY);
    cv::Mat closed = ImageProcessor::morphology(mask, 3 /* close */, 3, 2);
    return closed;
}

cv::Mat DefectPreprocessor::extract_roi(const cv::Mat& src, const cv::Rect& roi) {
    CV_Assert(!src.empty());
    cv::Rect clipped = roi & cv::Rect(0, 0, src.cols, src.rows);
    CV_Assert(clipped.area() > 0);
    return src(clipped).clone();
}

cv::Mat DefectPreprocessor::enhance(const cv::Mat& bgr, double clip_limit) {
    CV_Assert(!bgr.empty());
    cv::Mat gray = ImageProcessor::to_grayscale(bgr);
    cv::Mat equalized = ImageProcessor::clahe(gray, clip_limit, 8);
    return ImageProcessor::bilateral(equalized, 9, 60, 60);
}

DefectPreprocessor::ChannelStats DefectPreprocessor::channel_stats(const cv::Mat& bgr,
                                                                   const cv::Mat& mask) {
    CV_Assert(!bgr.empty());
    CV_Assert(bgr.channels() == 3);
    std::vector<cv::Mat> channels;
    cv::split(bgr, channels);
    ChannelStats stats;
    for (int c = 0; c < 3; ++c) {
        cv::Scalar mean, stddev;
        cv::meanStdDev(channels[c], mean, stddev,
                       (mask.empty() ? cv::noArray() : mask));
        stats.mean[c] = mean[0];
        stats.stddev[c] = stddev[0];
    }
    return stats;
}

}  // namespace fv
