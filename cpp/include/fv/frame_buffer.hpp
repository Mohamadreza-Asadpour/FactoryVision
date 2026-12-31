// FactoryVision Core - thread-safe frame buffering.
// Lock-free-adjacent ring buffer with drop-oldest policy: camera threads push
// frames at their own pace while inspection consumers always take the freshest
// frame, never a stale backlog.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.
#pragma once

#include <opencv2/core.hpp>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <mutex>
#include <string>
#include <atomic>

namespace fv {

using SteadyClock = std::chrono::steady_clock;

/// One buffered camera frame with identification and timestamps.
struct FrameRecord {
    std::uint64_t    frame_id{0};     ///< monotonically increasing id
    cv::Mat          image;           ///< frame payload (owned copy)
    std::chrono::steady_clock::time_point received_at{};  ///< intake timestamp
    std::string      source{"camera"};///< source tag (camera-01, video, simulated...)
};

/// Thread-safe bounded FIFO with drop-oldest eviction. All methods are safe to
/// call from multiple producer and consumer threads concurrently.
class FrameBuffer {
public:
    /// \param capacity maximum frames retained; must be >= 1.
    explicit FrameBuffer(std::size_t capacity);

    /// Default capacity of 8 frames - enough to smooth a short inspection burst.
    FrameBuffer() : FrameBuffer(8) {}

    /// Push a frame (copied). Evicts the oldest entry when full.
    /// \return the assigned frame id.
    std::uint64_t push(const cv::Mat& image, const std::string& source = "camera");

    /// Pop the newest frame. Blocks up to timeout_ms waiting for data.
    /// \return true and fills `out` on success; false on timeout.
    bool pop_latest(FrameRecord& out, int timeout_ms);

    /// Non-blocking pop; returns false immediately when empty.
    bool try_pop(FrameRecord& out);

    /// Current buffered frame count.
    std::size_t size() const;

    /// Total frames evicted by the drop-oldest policy (backpressure indicator).
    std::uint64_t dropped_count() const { return dropped_.load(std::memory_order_relaxed); }

    /// Total frames ever pushed (throughput counter).
    std::uint64_t pushed_count() const { return pushed_.load(std::memory_order_relaxed); }

    /// Wake all waiting consumers and empty the buffer (line stop).
    void clear();

private:
    void evict_locked();

    mutable std::mutex mutex_;
    std::condition_variable cv_;
    std::deque<FrameRecord> frames_;
    std::size_t capacity_;
    std::uint64_t next_id_{0};
    std::atomic<std::uint64_t> dropped_{0};
    std::atomic<std::uint64_t> pushed_{0};
};

}  // namespace fv
