// DefectPreprocessor unit tests - defect-separation operators.
#include <gtest/gtest.h>
#include <opencv2/imgproc.hpp>
#include "fv/defect_preprocessor.hpp"
#include "fv/image_processor.hpp"

namespace {
cv::Mat textured_gray(int w, int h) {
    // Deterministic mid-gray texture with mild vertical gradient.
    cv::Mat m(h, w, CV_8UC1);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x)
            m.at<uchar>(y, x) = cv::saturate_cast<uchar>(120 + ((x + y) % 7) - (y / 8));
    return m;
}
}  // namespace

TEST(DefectPreprocessor, TopHatHighlightsBrightStroke) {
    cv::Mat base = textured_gray(120, 120);
    cv::Mat with_bright_stroke = base.clone();
    cv::line(with_bright_stroke, {10, 60}, {110, 60}, cv::Scalar(255), 2);
    cv::Mat hat = fv::DefectPreprocessor::top_hat(with_bright_stroke, 25);
    // Stroke area is much brighter than the same area on a clean surface.
    cv::Mat clean_hat = fv::DefectPreprocessor::top_hat(base, 25);
    const cv::Rect band(10, 55, 100, 10);
    EXPECT_GT(cv::mean(hat(band))[0], cv::mean(clean_hat(band))[0] + 30);
}

TEST(DefectPreprocessor, BottomHatHighlightsDarkStroke) {
    cv::Mat base = textured_gray(120, 120);
    cv::Mat with_dark_scratch = base.clone();
    cv::line(with_dark_scratch, {10, 60}, {110, 60}, cv::Scalar(0), 2);
    cv::Mat hat = fv::DefectPreprocessor::bottom_hat(with_dark_scratch, 25);
    cv::Mat clean_hat = fv::DefectPreprocessor::bottom_hat(base, 25);
    const cv::Rect band(10, 55, 100, 10);
    EXPECT_GT(cv::mean(hat(band))[0], cv::mean(clean_hat(band))[0] + 30);
}

TEST(DefectPreprocessor, BackgroundModelIsPixelwiseMedian) {
    cv::Mat a = cv::Mat(50, 50, CV_8UC1, cv::Scalar(100));
    cv::Mat b = cv::Mat(50, 50, CV_8UC1, cv::Scalar(110));
    cv::Mat c = cv::Mat(50, 50, CV_8UC1, cv::Scalar(130));
    cv::Mat median = fv::DefectPreprocessor::background_model({a, b, c});
    EXPECT_DOUBLE_EQ(cv::mean(median)[0], 110.0);
    EXPECT_THROW(fv::DefectPreprocessor::background_model({}),
                 std::invalid_argument);
}

TEST(DefectPreprocessor, DifferenceMaskFlagsAnomaly) {
    cv::Mat bg = cv::Mat(80, 80, CV_8UC1, cv::Scalar(100));
    cv::Mat probe = cv::Mat(80, 80, CV_8UC1, cv::Scalar(100));
    cv::circle(probe, {40, 40}, 8, cv::Scalar(180), -1);  // contamination blob
    cv::Mat mask = fv::DefectPreprocessor::difference_mask(probe, bg, 20);
    EXPECT_GT(cv::countNonZero(mask), 50);
    EXPECT_LT(cv::countNonZero(mask), 400);
}

TEST(DefectPreprocessor, ExtractRoiClamps) {
    cv::Mat img(50, 60, CV_8UC1, cv::Scalar(9));
    cv::Mat roi = fv::DefectPreprocessor::extract_roi(img, {40, 30, 100, 100});
    EXPECT_EQ(roi.cols, 20);
    EXPECT_EQ(roi.rows, 20);
}

TEST(DefectPreprocessor, EnhanceKeepsSizeAndMono) {
    cv::Mat bgr;
    cv::cvtColor(textured_gray(90, 70), bgr, cv::COLOR_GRAY2BGR);
    cv::Mat out = fv::DefectPreprocessor::enhance(bgr, 2.5);
    EXPECT_EQ(out.cols, 90);
    EXPECT_EQ(out.rows, 70);
    EXPECT_EQ(out.channels(), 1);
}

TEST(DefectPreprocessor, ChannelStatsComputesMeans) {
    cv::Mat img(20, 20, CV_8UC3, cv::Scalar(10, 100, 200));
    auto s = fv::DefectPreprocessor::channel_stats(img);
    EXPECT_NEAR(s.mean[0], 10.0, 1e-6);
    EXPECT_NEAR(s.mean[1], 100.0, 1e-6);
    EXPECT_NEAR(s.mean[2], 200.0, 1e-6);
    EXPECT_NEAR(s.stddev[0], 0.0, 1e-6);
}

TEST(DefectPreprocessor, DenoiseModesAllValid) {
    cv::Mat noisy = textured_gray(64, 64);
    for (const char* mode : {"gaussian", "median", "bilateral"}) {
        cv::Mat out = fv::DefectPreprocessor::denoise(noisy, mode);
        EXPECT_EQ(out.size(), noisy.size()) << "mode=" << mode;
    }
    EXPECT_THROW(fv::DefectPreprocessor::denoise(noisy, "unknown"),
                 std::invalid_argument);
}
