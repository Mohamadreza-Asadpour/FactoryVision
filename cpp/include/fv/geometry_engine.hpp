// FactoryVision Core - geometry engine interface.
// Contour extraction, part localization, calibrated dimension measurement and
// perspective correction for industrial inspection.
//
// FactoryVision AI - Intelligent Quality Control for Modern Manufacturing.
#pragma once

#include <opencv2/core.hpp>
#include <vector>
#include <string>

namespace fv {

/// Shape descriptors computed for one detected contour.
struct ContourFeatures {
    double area{0.0};            ///< contour area (px^2)
    double perimeter{0.0};       ///< arc length (px)
    cv::Rect  bbox;              ///< axis-aligned bounding box
    cv::Point2f centroid{0, 0};  ///< intensity-of-area centroid
    double aspect_ratio{0.0};    ///< bbox width / height (>= 1)
    double circularity{0.0};     ///< 4*pi*area/perimeter^2, 1.0 for a perfect circle
    double extent{0.0};          ///< contour area / bbox area
    double solidity{0.0};        ///< contour area / convex-hull area
    double rotation_deg{0.0};    ///< min-area-rect rotation (-90..90)
    double rect_width{0.0};      ///< min-area-rect short side (px)
    double rect_height{0.0};     ///< min-area-rect long side (px)
    std::vector<cv::Point> points;  ///< polygon approximation of the contour
};

/// Result of a calibrated dimension measurement.
struct DimensionResult {
    double width_mm{0.0};
    double height_mm{0.0};
    double rotation_deg{0.0};
    double circularity{0.0};
    double width_tolerance_mm{0.0};   ///< tolerance applied during evaluation
    double height_tolerance_mm{0.0};
    bool   within_tolerance{true};
    std::string notes;
};

/// Extracts and scores contours from binary/edge images.
class ContourAnalyzer {
public:
    /// Retrieve external contours of a binary image (RETR_EXTERNAL, chain approx).
    static std::vector<std::vector<cv::Point>> find_contours(const cv::Mat& binary);

    /// Compute the full feature set for one contour.
    static ContourFeatures describe(const std::vector<cv::Point>& contour,
                                    double polygon_epsilon_ratio = 0.02);

    /// Largest contour by area (empty optional-like: features.area == 0 when none).
    static bool largest_contour(const cv::Mat& binary, std::vector<cv::Point>& out);

    /// Find internal holes (RETR_CCOMP, hierarchy child level) - used for
    /// missing-component checks (e.g. bolt holes, mounting slots).
    static std::vector<std::vector<cv::Point>> find_holes(const cv::Mat& binary);
};

/// Calibrated geometric measurement engine.
class GeometryEngine {
public:
    /// Construct with a pixel-per-millimeter calibration factor.
    explicit GeometryEngine(double pixels_per_mm);

    /// Calibrate from a known reference object width (in mm) and its measured
    /// width in pixels - standard industrial calibration procedure.
    static GeometryEngine from_reference(double reference_width_mm, double measured_width_px);

    double pixels_per_mm() const { return pixels_per_mm_; }

    /// Full feature set for the largest object in `binary` (empty features if none).
    static ContourFeatures analyze_part(const cv::Mat& binary);

    /// Convert min-area-rect dimensions of a contour to millimeters and evaluate
    /// them against symmetric tolerances. When expected dimensions are provided
    /// (> 0) they act as the product-spec reference; otherwise circular parts
    /// are checked for internal width/height consistency only.
    DimensionResult measure_dimensions(const std::vector<cv::Point>& contour,
                                       double width_tol_mm, double height_tol_mm,
                                       double expected_width_mm = 0.0,
                                       double expected_height_mm = 0.0) const;

    /// Perspective-correct a quadrilateral region of the source image.
    /// src_points order: top-left, top-right, bottom-right, bottom-left.
    static cv::Mat perspective_correct(const cv::Mat& src,
                                       const std::vector<cv::Point2f>& src_points,
                                       int out_width, int out_height);

    /// Estimate the dominant orientation of a part (-90..90 degrees) from its contour.
    static double estimate_rotation(const std::vector<cv::Point>& contour);

private:
    double pixels_per_mm_;
};

}  // namespace fv
