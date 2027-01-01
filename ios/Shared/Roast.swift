import Foundation
import ActivityKit

struct Roast: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        let started: Date
    }
    let batch: Int
    let location: String
    let epoch: Int
}
