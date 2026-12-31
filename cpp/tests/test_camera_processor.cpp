// CameraProcessor unit tests - intake gating and buffer integration.
#include <gtest/gtest.h>
#include <opencv2/core.hpp>
#include "fv/camera_processor.hpp"

namespace {
cv::Mat textured_frame(int w = 160, int h = 120) {
    cv::Mat m(h, w, CV_8UC3);
    cv::randu(m, cv::Scalar(90, 90, 90), cv::Scalar(180, 180, 180));
    return m;
}
}  // namespace

TEST(CameraProcessor, AcceptsGoodFrameAndAssignsIds) {
    fv::CameraProcessor cam;
    auto intake = cam.process_frame(textured_frame(), "camera-01");
    EXPECT_TRUE(intake.accepted);
    EXPECT_GT(intake.frame_id, 0u);
    EXPECT_FALSE(intake.preprocessed.empty());
    EXPECT_GE(intake.elapsed_ms, 0.0);
    EXPECT_EQ(intake.source, "camera-01");
}

TEST(CameraProcessor, RejectsBlackFrames) {
    fv::CameraProcessor cam;
    auto intake = cam.process_frame(cv::Mat::zeros(120, 160, CV_8UC3), "camera-01");
    EXPECT_FALSE(intake.accepted);
    EXPECT_EQ(intake.frame_id, 0u);       // no id issued for rejected frames
    EXPECT_TRUE(intake.preprocessed.empty());
    EXPECT_NE(intake.quality.reason.find("black"), std::string::npos);
}

TEST(CameraProcessor, RejectsTinyAndBlurredFrames) {
    fv::CameraProcessor cam;
    auto tiny = cam.process_frame(cv::Mat(8, 8, CV_8UC3, cv::Scalar(128)), "camera-01");
    EXPECT_FALSE(tiny.accepted);

    fv::CameraProcessor strict({.min_width = 32, .min_height = 32,
                                .min_brightness = 30.0, .max_brightness = 245.0,
                                .min_contrast = 8.0, .min_sharpness = 1e6});
    auto blurred = strict.process_frame(textured_frame(), "camera-01");
    EXPECT_FALSE(blurred.accepted);
    EXPECT_NE(blurred.quality.reason.find("blur"), std::string::npos);
}

TEST(CameraProcessor, QualityGateIsConfigurable) {
    fv::CameraProcessor cam;
    cam.set_gate({.min_width = 32, .min_height = 32, .min_brightness = 10.0,
                  .max_brightness = 250.0, .min_contrast = 2.0, .min_sharpness = 0.1});
    auto intake = cam.process_frame(textured_frame(40, 40), "camera-01");
    EXPECT_TRUE(intake.accepted);
}

TEST(CameraProcessor, SubmitConsumeRoundtrip) {
    fv::CameraProcessor cam;
    const auto id = cam.submit(textured_frame(), "line01");
    ASSERT_GT(id, 0u);
    fv::FrameRecord rec;
    ASSERT_TRUE(cam.consume_frame(rec, 500));
    EXPECT_EQ(rec.frame_id, id);
    EXPECT_EQ(rec.source, "line01");
    EXPECT_EQ(cam.buffer().size(), 0u);
}

TEST(CameraProcessor, RejectedFramesNeverReachBuffer) {
    fv::CameraProcessor cam;
    cam.submit(cv::Mat::zeros(50, 50, CV_8UC3), "camera-01");
    EXPECT_EQ(cam.buffer().size(), 0u);
    fv::FrameRecord rec;
    EXPECT_FALSE(cam.consume_frame(rec, 30));
}
