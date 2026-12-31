// GeometryEngine unit tests - calibrated measurement on synthetic parts.
#include <gtest/gtest.h>
#include <opencv2/imgproc.hpp>
#include "fv/geometry_engine.hpp"

namespace {
std::vector<cv::Point> mask_contour(const cv::Mat& mask) {
    std::vector<std::vector<cv::Point>> cs;
    cv::findContours(mask.clone(), cs, cv::RETR_EXTERNAL, cv::CHAIN_APPROX_SIMPLE);
    return cs.empty() ? std::vector<cv::Point>{} : cs.front();
}
}  // namespace

TEST(ContourAnalyzer, DetectsCircleAndComputesCircularity) {
    cv::Mat mask = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::circle(mask, {100, 100}, 60, cv::Scalar(255), -1);
    auto contour = mask_contour(mask);
    ASSERT_FALSE(contour.empty());
    auto f = fv::ContourAnalyzer::describe(contour);
    EXPECT_NEAR(f.circularity, 1.0, 0.13);  // CHAIN_APPROX polygon perimeter
    EXPECT_NEAR(f.area, CV_PI * 60.0 * 60.0, 250.0);
    EXPECT_NEAR(f.centroid.x, 100.0, 1.5);
    EXPECT_NEAR(f.centroid.y, 100.0, 1.5);
    EXPECT_NEAR(f.solidity, 1.0, 0.02);  // circle is convex (rasterized)
}

TEST(ContourAnalyzer, SquareHasHighSolidityLowCircularity) {
    cv::Mat mask = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::rectangle(mask, cv::Rect(50, 50, 100, 100), cv::Scalar(255), -1);
    auto f = fv::ContourAnalyzer::describe(mask_contour(mask));
    EXPECT_NEAR(f.solidity, 1.0, 0.02);
    EXPECT_LT(f.circularity, 0.9);
    EXPECT_NEAR(f.aspect_ratio, 1.0, 0.05);
    EXPECT_EQ(f.bbox.width, 100);
    EXPECT_EQ(f.bbox.height, 100);
}

TEST(ContourAnalyzer, LargestContourSelection) {
    cv::Mat mask = cv::Mat::zeros(300, 300, CV_8UC1);
    cv::rectangle(mask, cv::Rect(10, 10, 30, 30), cv::Scalar(255), -1);   // small
    cv::rectangle(mask, cv::Rect(100, 100, 150, 150), cv::Scalar(255), -1); // large
    std::vector<cv::Point> contour;
    ASSERT_TRUE(fv::ContourAnalyzer::largest_contour(mask, contour));
    EXPECT_GT(fv::ContourAnalyzer::describe(contour).area, 100 * 100 - 10);
}

TEST(ContourAnalyzer, FindsInternalHoles) {
    cv::Mat mask = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::rectangle(mask, cv::Rect(20, 20, 160, 160), cv::Scalar(255), -1);
    cv::circle(mask, {60, 60}, 15, cv::Scalar(0), -1);   // hole 1
    cv::circle(mask, {140, 140}, 15, cv::Scalar(0), -1); // hole 2
    auto holes = fv::ContourAnalyzer::find_holes(mask);
    EXPECT_EQ(holes.size(), 2u);
}

TEST(GeometryEngine, CalibrationFromReference) {
    auto engine = fv::GeometryEngine::from_reference(10.0, 100.0);
    EXPECT_NEAR(engine.pixels_per_mm(), 10.0, 1e-9);
    EXPECT_THROW(fv::GeometryEngine::from_reference(0, 100), std::invalid_argument);
    EXPECT_THROW(fv::GeometryEngine(-1.0), std::invalid_argument);
}

TEST(GeometryEngine, DimensionMeasurementWithinAndOutOfRange) {
    // Part drawn 120 px wide -> 12 mm at 10 px/mm calibration.
    cv::Mat mask = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::rectangle(mask, cv::Rect(40, 40, 120, 120), cv::Scalar(255), -1);
    auto contour = mask_contour(mask);
    fv::GeometryEngine engine(10.0);

    auto ok = engine.measure_dimensions(contour, 0.5, 0.5, 12.0, 12.0);
    EXPECT_NEAR(ok.width_mm, 12.0, 0.2);
    EXPECT_NEAR(ok.height_mm, 12.0, 0.2);
    EXPECT_TRUE(ok.within_tolerance);

    // Same spec against a deliberately oversize 130 px part (13 mm).
    cv::Mat mask2 = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::rectangle(mask2, cv::Rect(40, 40, 130, 130), cv::Scalar(255), -1);
    auto oversize = engine.measure_dimensions(mask_contour(mask2), 0.1, 0.1, 12.0, 12.0);
    EXPECT_FALSE(oversize.within_tolerance);
    EXPECT_GT(oversize.width_mm, 12.5);
}

TEST(GeometryEngine, RotationEstimation) {
    cv::Mat mask = cv::Mat::zeros(200, 200, CV_8UC1);
    cv::RotatedRect rr({100, 100}, {120, 40}, 30.0);
    cv::Point2f verts[4];
    rr.points(verts);
    std::vector<cv::Point> poly;
    for (auto& v : verts) poly.emplace_back(cvRound(v.x), cvRound(v.y));
    cv::fillPoly(mask, poly, cv::Scalar(255));
    double angle = fv::GeometryEngine::estimate_rotation(mask_contour(mask));
    EXPECT_NEAR(std::abs(angle), 30.0, 1.5);
}

TEST(GeometryEngine, PerspectiveCorrectMapsCorners) {
    // Source: full white canvas, insert a marker at (40, 40).
    cv::Mat src = cv::Mat::zeros(100, 100, CV_8UC1);
    src.setTo(200);
    src.at<uchar>(40, 40) = 255;
    // Warp the FULL canvas onto a 2x output -> scale x2, marker lands at (80, 80).
    std::vector<cv::Point2f> quad = {{0, 0}, {99, 0}, {99, 99}, {0, 99}};
    cv::Mat out = fv::GeometryEngine::perspective_correct(src, quad, 200, 200);
    ASSERT_EQ(out.size(), cv::Size(200, 200));
    double mn, mx; cv::Point mn_p, mx_p;
    cv::minMaxLoc(out, &mn, &mx, &mn_p, &mx_p);
    EXPECT_NEAR(mx_p.x, 80, 2);
    EXPECT_NEAR(mx_p.y, 80, 2);
    EXPECT_GE(mx, 230.0);
}

TEST(GeometryEngine, AnalyzePartOnRealBinaryImage) {
    cv::Mat mask = cv::Mat::zeros(240, 240, CV_8UC1);
    cv::circle(mask, {120, 120}, 80, cv::Scalar(255), -1);
    auto f = fv::GeometryEngine::analyze_part(mask);
    EXPECT_GT(f.area, 0);
    EXPECT_NEAR(f.circularity, 1.0, 0.13);  // polygon perimeter overestimates
    EXPECT_NEAR(f.bbox.width, 160, 2);
}
