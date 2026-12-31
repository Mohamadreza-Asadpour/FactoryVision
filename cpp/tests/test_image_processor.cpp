// ImageProcessor unit tests - synthetic images, no external fixtures.
#include <gtest/gtest.h>
#include <opencv2/imgproc.hpp>
#include "fv/image_processor.hpp"

namespace {
cv::Mat make_gradient_bgr(int w, int h, uchar base = 128) {
    cv::Mat img(h, w, CV_8UC3);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x)
            img.at<cv::Vec3b>(y, x) = cv::Vec3b(
                cv::saturate_cast<uchar>(base + x % 40 - 20),
                cv::saturate_cast<uchar>(base + y % 40 - 20), base);
    return img;
}
}  // namespace

TEST(ImageProcessor, GaussianBlurPreservesGeometry) {
    cv::Mat src = make_gradient_bgr(64, 48);
    cv::Mat out = fv::ImageProcessor::gaussian_blur(src, 5, 1.5);
    EXPECT_EQ(out.size(), src.size());
    EXPECT_EQ(out.type(), CV_8UC3);
}

TEST(ImageProcessor, MedianBlurSuppressesImpulseNoise) {
    cv::Mat src = make_gradient_bgr(100, 100);
    cv::Mat noisy = src.clone();
    for (int i = 0; i < 800; ++i) {  // salt & pepper
        noisy.at<cv::Vec3b>(rand() % 100, rand() % 100) =
            cv::Vec3b(0, 0, 0);
    }
    cv::Mat denoised = fv::ImageProcessor::median_blur(noisy, 5);
    cv::Mat d1, d2;
    cv::absdiff(noisy, src, d1);
    cv::absdiff(denoised, src, d2);
    EXPECT_LT(cv::mean(d2)[0], cv::mean(d1)[0]);  // closer to ground truth
}

TEST(ImageProcessor, ResizeProducesRequestedSize) {
    cv::Mat src = make_gradient_bgr(200, 100);
    cv::Mat out = fv::ImageProcessor::resize(src, 64, 32, cv::INTER_AREA);
    EXPECT_EQ(out.cols, 64);
    EXPECT_EQ(out.rows, 32);
    cv::Mat capped = fv::ImageProcessor::resize_max_edge(src, 100);
    EXPECT_EQ(std::max(capped.cols, capped.rows), 100);
    EXPECT_EQ(capped.cols, 100);  // wide image: width capped
    EXPECT_EQ(capped.rows, 50);
}

TEST(ImageProcessor, CannyFindsSyntheticEdges) {
    cv::Mat img = cv::Mat::zeros(100, 100, CV_8UC1);
    cv::rectangle(img, cv::Rect(20, 20, 60, 60), cv::Scalar(255), -1);
    cv::Mat edges = fv::ImageProcessor::canny(img, 50, 150);
    EXPECT_EQ(edges.type(), CV_8UC1);
    EXPECT_GT(cv::countNonZero(edges), 100);  // perimeter of the square
}

TEST(ImageProcessor, MorphologyOpenRemovesSpeckles) {
    cv::Mat img = cv::Mat::zeros(100, 100, CV_8UC1);
    cv::rectangle(img, cv::Rect(30, 30, 40, 40), cv::Scalar(255), -1);
    cv::rectangle(img, cv::Rect(10, 10, 2, 2), cv::Scalar(255), -1);  // speckle
    cv::Mat opened = fv::ImageProcessor::morphology(img, 2 /* open */, 5, 1);
    // Speckle removed, main rectangle retained.
    EXPECT_EQ(cv::countNonZero(opened(cv::Range(50, 51), cv::Range(30, 70))), 40);
    EXPECT_EQ(cv::countNonZero(opened(cv::Rect(10, 10, 2, 2))), 0);
}

TEST(ImageProcessor, OtsuSeparatesBimodalHistogram) {
    cv::Mat img = cv::Mat::zeros(50, 50, CV_8UC1);
    cv::rectangle(img, cv::Rect(0, 0, 25, 50), cv::Scalar(40), -1);
    cv::rectangle(img, cv::Rect(25, 0, 25, 50), cv::Scalar(220), -1);
    cv::Mat bin = fv::ImageProcessor::threshold_otsu(img);
    const int white = cv::countNonZero(bin);
    EXPECT_NEAR(white, 25 * 50, 60);
}

TEST(ImageProcessor, QualityMetricsFlagBlackAndBlurryFrames) {
    cv::Mat sharp = make_gradient_bgr(120, 120, 160);
    auto q_sharp = fv::ImageProcessor::assess_quality(sharp);
    EXPECT_TRUE(q_sharp.valid);
    EXPECT_GT(q_sharp.sharpness, 10.0);

    cv::Mat black = cv::Mat::zeros(120, 120, CV_8UC3);
    auto q_black = fv::ImageProcessor::assess_quality(black);
    EXPECT_FALSE(q_black.valid);

    cv::Mat blurry = fv::ImageProcessor::gaussian_blur(sharp, 21, 8.0);
    auto q_blurry = fv::ImageProcessor::assess_quality(blurry);
    EXPECT_LT(q_blurry.sharpness, q_sharp.sharpness);
}

TEST(ImageProcessor, NormalizeMapsToUnitRange) {
    cv::Mat gray = fv::ImageProcessor::to_grayscale(make_gradient_bgr(64, 64));
    cv::Mat f = fv::ImageProcessor::normalize(gray);
    EXPECT_EQ(f.type(), CV_32FC1);
    double mn = 0, mx = 0;
    cv::minMaxLoc(f, &mn, &mx);
    EXPECT_GE(mn, 0.0);
    EXPECT_LE(mx, 1.0);
}

TEST(ImageProcessor, SharpenIncreasesLaplacianVariance) {
    cv::Mat src = fv::ImageProcessor::gaussian_blur(make_gradient_bgr(120, 120), 9, 3.0);
    cv::Mat sharp = fv::ImageProcessor::sharpen(src, 0.8);
    EXPECT_GT(fv::ImageProcessor::assess_quality(sharp).sharpness,
              fv::ImageProcessor::assess_quality(src).sharpness);
}
