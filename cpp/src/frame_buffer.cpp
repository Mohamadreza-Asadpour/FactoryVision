#include "fv/frame_buffer.hpp"

#include <utility>

namespace fv {

FrameBuffer::FrameBuffer(std::size_t capacity)
    : capacity_(std::max<std::size_t>(capacity, 1)) {}

std::uint64_t FrameBuffer::push(const cv::Mat& image, const std::string& source) {
    if (image.empty()) return 0;
    {
        std::unique_lock<std::mutex> lock(mutex_);
        while (frames_.size() >= capacity_) evict_locked();
        FrameRecord record;
        record.frame_id = ++next_id_;
        record.image = image.clone();  // buffer owns its payload
        record.received_at = SteadyClock::now();
        record.source = source;
        frames_.emplace_back(std::move(record));
    }
    cv_.notify_one();
    return pushed_.fetch_add(1, std::memory_order_relaxed) + 1;
}

void FrameBuffer::evict_locked() {
    frames_.pop_front();
    dropped_.fetch_add(1, std::memory_order_relaxed);
}

bool FrameBuffer::pop_latest(FrameRecord& out, int timeout_ms) {
    std::unique_lock<std::mutex> lock(mutex_);
    const bool ok = cv_.wait_for(lock, std::chrono::milliseconds(timeout_ms),
                                 [this] { return !frames_.empty(); });
    if (!ok) return false;
    out = std::move(frames_.back());
    frames_.pop_back();
    // Drop any older backlog: consumers always want the freshest frame.
    while (!frames_.empty()) evict_locked();
    return true;
}

bool FrameBuffer::try_pop(FrameRecord& out) {
    std::unique_lock<std::mutex> lock(mutex_);
    if (frames_.empty()) return false;
    out = std::move(frames_.back());
    frames_.pop_back();
    return true;
}

std::size_t FrameBuffer::size() const {
    std::unique_lock<std::mutex> lock(mutex_);
    return frames_.size();
}

void FrameBuffer::clear() {
    {
        std::unique_lock<std::mutex> lock(mutex_);
        while (!frames_.empty()) evict_locked();
    }
    cv_.notify_all();
}

}  // namespace fv
