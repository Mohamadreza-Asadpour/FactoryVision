// FrameBuffer unit tests - thread-safety and drop-oldest behavior.
#include <gtest/gtest.h>
#include <opencv2/core.hpp>
#include <atomic>
#include <thread>
#include <vector>
#include "fv/frame_buffer.hpp"

namespace {
cv::Mat frame(int value) {
    cv::Mat m(8, 8, CV_8UC1);
    m.setTo(value);
    return m;
}
}  // namespace

TEST(FrameBuffer, PushPopFIFOAndOwnership) {
    fv::FrameBuffer fb(4);
    const auto id1 = fb.push(frame(11), "cam");
    const auto id2 = fb.push(frame(22), "cam");
    EXPECT_EQ(id2, id1 + 1);
    EXPECT_EQ(fb.size(), 2u);

    fv::FrameRecord rec;
    ASSERT_TRUE(fb.try_pop(rec));
    EXPECT_EQ(rec.frame_id, id2);            // newest first
    EXPECT_EQ(cv::mean(rec.image)[0], 22.0); // buffer owns a copy
    ASSERT_TRUE(fb.try_pop(rec));
    EXPECT_EQ(rec.frame_id, id1);
    EXPECT_FALSE(fb.try_pop(rec));
}

TEST(FrameBuffer, DropOldestEviction) {
    fv::FrameBuffer fb(2);
    for (int v = 1; v <= 5; ++v) fb.push(frame(v), "cam");
    EXPECT_EQ(fb.size(), 2u);
    EXPECT_EQ(fb.dropped_count(), 3u);
    fv::FrameRecord rec;
    ASSERT_TRUE(fb.try_pop(rec));
    EXPECT_EQ(cv::mean(rec.image)[0], 5.0);  // freshest frame survives
}

TEST(FrameBuffer, PopLatestDropsBacklog) {
    fv::FrameBuffer fb(8);
    for (int v = 1; v <= 6; ++v) fb.push(frame(v), "cam");
    fv::FrameRecord rec;
    ASSERT_TRUE(fb.pop_latest(rec, 100));
    EXPECT_EQ(cv::mean(rec.image)[0], 6.0);
    EXPECT_EQ(fb.size(), 0u);  // backlog cleared for the consumer
}

TEST(FrameBuffer, BlockingPopTimesOut) {
    fv::FrameBuffer fb(4);
    fv::FrameRecord rec;
    const auto t0 = std::chrono::steady_clock::now();
    EXPECT_FALSE(fb.pop_latest(rec, 80));
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count();
    EXPECT_GE(ms, 60);
    EXPECT_LT(ms, 1000);
}

TEST(FrameBuffer, BlockingPopWakesOnPush) {
    fv::FrameBuffer fb(4);
    std::thread producer([&] {
        std::this_thread::sleep_for(std::chrono::milliseconds(30));
        fb.push(frame(77), "cam");
    });
    fv::FrameRecord rec;
    ASSERT_TRUE(fb.pop_latest(rec, 2000));
    EXPECT_EQ(cv::mean(rec.image)[0], 77.0);
    producer.join();
}

TEST(FrameBuffer, ClearReleasesWaitingConsumers) {
    fv::FrameBuffer fb(4);
    std::thread consumer([&] {
        fv::FrameRecord rec;
        const bool ok = fb.pop_latest(rec, 2000);
        EXPECT_FALSE(ok);  // wake-up without data returns false
    });
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    fb.clear();
    consumer.join();
}

TEST(FrameBuffer, MultithreadedProducerConsumerSmoke) {
    fv::FrameBuffer fb(16);
    std::atomic<int> consumed{0};
    constexpr int kFrames = 200;

    std::thread producer([&] {
        for (int i = 0; i < kFrames; ++i) fb.push(frame(i % 255), "stress");
    });
    std::thread consumer([&] {
        fv::FrameRecord rec;
        while (consumed.load() < 1) {
            if (fb.pop_latest(rec, 50)) consumed.fetch_add(1);
            if (fb.pushed_count() >= kFrames && fb.size() == 0) break;
        }
    });
    producer.join();
    consumer.join();
    EXPECT_GE(fb.pushed_count(), static_cast<std::uint64_t>(kFrames));
    EXPECT_GE(consumed.load(), 1);
}
