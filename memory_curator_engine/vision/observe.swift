import Foundation
import Vision
import ImageIO

// One local batch. Never send source files to a service.
let paths = try JSONDecoder().decode([String].self, from: FileHandle.standardInput.readDataToEndOfFile())
for path in paths {
    autoreleasepool {
        do {
            let url = URL(fileURLWithPath: path)
            guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
                  let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                    kCGImageSourceCreateThumbnailFromImageAlways: true,
                    kCGImageSourceCreateThumbnailWithTransform: true,
                    kCGImageSourceThumbnailMaxPixelSize: 1600
                  ] as CFDictionary) else { print("{}"); return }
            let text = VNRecognizeTextRequest()
            text.recognitionLevel = .accurate
            let tags = VNClassifyImageRequest()
            let faces = VNDetectFaceRectanglesRequest()
            let people = VNDetectHumanRectanglesRequest()
            try VNImageRequestHandler(cgImage: image, options: [:]).perform([faces, people, tags, text])
            let result: [String: Any] = [
                "faces": faces.results?.count ?? 0,
                "people": people.results?.count ?? 0,
                "tags": (tags.results ?? []).filter { $0.confidence >= 0.3 }.prefix(6).map { $0.identifier },
                "text": (text.results ?? []).compactMap {
                    guard let line = $0.topCandidates(1).first, line.confidence >= 0.6 else { return nil as String? }
                    return line.string
                }
            ]
            let data = try JSONSerialization.data(withJSONObject: result)
            print(String(decoding: data, as: UTF8.self))
        } catch { print("{}") }
    }
}
