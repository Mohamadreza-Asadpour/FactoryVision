#include "fv/geometry_engine.hpp"

#include <opencv2/imgproc.hpp>
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace fv {

std::vector<std::vector<cv::Point>> ContourAnalyzer::find_contours(const cv::Mat& binary) {
    CV_Assert(!binary.empty());
    std::vector<std::vector<cv::Point>> contours;
    cv::findContours(binary.clone(), contours, cv::RETR_EXTERNAL, cv::CHAIN_APPROX_SIMPLE);
    return contours;
}

std::vector<std::vector<cv::Point>> ContourAnalyzer::find_holes(const cv::Mat& binary) {
    CV_Assert(!binary.empty());
    // RETR_CCOMP: two-level hierarchy -> holes are the child contours.
    std::vector<std::vector<cv::Point>> contours;
    std::vector<cv::Vec4i> hierarchy;
    cv::findContours(binary.clone(), contours, hierarchy, cv::RETR_CCOMP,
                     cv::CHAIN_APPROX_SIMPLE);
    std::vector<std::vector<cv::Point>> holes;
    for (std::size_t i = 0; i < contours.size(); ++i) {
        if (hierarchy[i][3] >= 0) holes.push_back(contours[i]);  // has parent -> hole
    }
    return holes;
}

ContourFeatures ContourAnalyzer::describe(const std::vector<cv::Point>& contour,
                                          double polygon_epsilon_ratio) {
    ContourFeatures f;
    if (contour.size() < 4) return f;  // rectangles yield exactly 4 points

    f.area = cv::contourArea(contour);
    f.perimeter = cv::arcLength(contour, true);
    f.bbox = cv::boundingRect(contour);

    const cv::Moments mu = cv::moments(contour);
    if (mu.m00 > 0) f.centroid = cv::Point2f(
        static_cast<float>(mu.m10 / mu.m00), static_cast<float>(mu.m01 / mu.m00));

    f.aspect_ratio = (f.bbox.height > 0)
        ? std::max(static_cast<double>(f.bbox.width) / f.bbox.height,
                   static_cast<double>(f.bbox.height) / f.bbox.width)
        : 0.0;
    f.circularity = (f.perimeter > 0)
        ? (4.0 * CV_PI * f.area) / (f.perimeter * f.perimeter) : 0.0;
    f.extent = (f.bbox.area() > 0)
        ? f.area / static_cast<double>(f.bbox.area()) : 0.0;

    std::vector<cv::Point> hull;
    cv::convexHull(contour, hull);
    const double hull_area = cv::contourArea(hull);
    f.solidity = (hull_area > 0) ? f.area / hull_area : 0.0;

    const cv::RotatedRect rect = cv::minAreaRect(contour);
    // Normalize into (-45, 45]: rectangular parts are 90-degree-symmetric,
    // so a raw OpenCV angle of 90 on an axis-aligned part means "no rotation".
    double angle = rect.angle;
    if (rect.size.width < rect.size.height) angle += 90.0;
    while (angle > 45.0) angle -= 90.0;
    while (angle <= -45.0) angle += 90.0;
    f.rotation_deg = angle;
    f.rect_width = std::min(rect.size.width, rect.size.height);
    f.rect_height = std::max(rect.size.width, rect.size.height);

    std::vector<cv::Point> approx;
    cv::approxPolyDP(contour, approx,
                     polygon_epsilon_ratio * f.perimeter, true);
    f.points = std::move(approx);
    return f;
}

bool ContourAnalyzer::largest_contour(const cv::Mat& binary, std::vector<cv::Point>& out) {
    auto contours = find_contours(binary);
    out.clear();
    const auto it = std::max_element(contours.begin(), contours.end(),
        [](const auto& a, const auto& b) {
            return cv::contourArea(a) < cv::contourArea(b);
        });
    if (it == contours.end() || cv::contourArea(*it) <= 0) return false;
    out = *it;
    return true;
}

GeometryEngine::GeometryEngine(double pixels_per_mm) : pixels_per_mm_(pixels_per_mm) {
    if (pixels_per_mm_ <= 0) throw std::invalid_argument("pixels_per_mm must be positive");
}

GeometryEngine GeometryEngine::from_reference(double reference_width_mm,
                                              double measured_width_px) {
    if (reference_width_mm <= 0 || measured_width_px <= 0)
        throw std::invalid_argument("reference dimensions must be positive");
    return GeometryEngine(measured_width_px / reference_width_mm);
}

ContourFeatures GeometryEngine::analyze_part(const cv::Mat& binary) {
    std::vector<cv::Point> contour;
    if (!ContourAnalyzer::largest_contour(binary, contour)) return ContourFeatures{};
    return ContourAnalyzer::describe(contour);
}

DimensionResult GeometryEngine::measure_dimensions(const std::vector<cv::Point>& contour,
                                                   double width_tol_mm,
                                                   double height_tol_mm,
                                                   double expected_width_mm,
                                                   double expected_height_mm) const {
    const ContourFeatures f = ContourAnalyzer::describe(contour);
    DimensionResult r;
    r.width_mm = f.rect_width / pixels_per_mm_;
    r.height_mm = f.rect_height / pixels_per_mm_;
    r.rotation_deg = estimate_rotation(contour);
    r.circularity = f.circularity;
    r.width_tolerance_mm = width_tol_mm;
    r.height_tolerance_mm = height_tol_mm;
    r.within_tolerance = true;

    // Product-spec comparison (primary industrial check).
    if (expected_width_mm > 0 &&
        std::abs(r.width_mm - expected_width_mm) > width_tol_mm)
        r.within_tolerance = false;
    if (expected_height_mm > 0 &&
        std::abs(r.height_mm - expected_height_mm) > height_tol_mm)
        r.within_tolerance = false;

    // Circular parts with no explicit spec: diameter self-consistency check.
    if (expected_width_mm <= 0 && expected_height_mm <= 0 && f.circularity > 0.85) {
        if (std::abs(r.height_mm - r.width_mm) > height_tol_mm)
            r.within_tolerance = false;
    }
    r.notes = (r.within_tolerance) ? "dimensions nominal"
                                   : "dimension deviation exceeds tolerance";
    return r;
}

cv::Mat GeometryEngine::perspective_correct(const cv::Mat& src,
                                            const std::vector<cv::Point2f>& src_points,
                                            int out_width, int out_height) {
    CV_Assert(!src.empty());
    CV_Assert(src_points.size() == 4);
    CV_Assert(out_width > 0 && out_height > 0);
    std::vector<cv::Point2f> dst = {
        cv::Point2f(0, 0),
        cv::Point2f(static_cast<float>(out_width - 1), 0),
        cv::Point2f(static_cast<float>(out_width - 1), static_cast<float>(out_height - 1)),
        cv::Point2f(0, static_cast<float>(out_height - 1))};
    const cv::Mat transform = cv::getPerspectiveTransform(src_points, dst);
    cv::Mat warped;
    cv::warpPerspective(src, warped, transform, cv::Size(out_width, out_height),
                        cv::INTER_LINEAR, cv::BORDER_REPLICATE);
    return warped;
}

double GeometryEngine::estimate_rotation(const std::vector<cv::Point>& contour) {
    if (contour.size() < 4) return 0.0;
    const cv::RotatedRect rect = cv::minAreaRect(contour);
    // Normalize OpenCV's angle convention into (-45, 45]:
    // rectangular parts are 90-degree-symmetric, so 90 == 0.
    double angle = rect.angle;
    if (rect.size.width < rect.size.height) angle += 90.0;
    while (angle > 45.0) angle -= 90.0;
    while (angle <= -45.0) angle += 90.0;
    return angle;
}

}  // namespace fv
