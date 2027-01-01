import ActivityKit
import WidgetKit
import SwiftUI

@main
struct RoastWidget: Widget {
    private let pink = Color(red: 1, green: 0.58, blue: 0.79)

    private func clock(_ date: Date) -> some View {
        Text(date, style: .timer)
            .monospacedDigit().lineLimit(1).minimumScaleFactor(0.65)
            .accessibilityLabel("Elapsed roasting time")
    }

    var body: some WidgetConfiguration {
        ActivityConfiguration(for: Roast.self) { context in
            HStack(spacing: 16) {
                Image(systemName: "cup.and.saucer.fill").foregroundStyle(pink)
                VStack(alignment: .leading, spacing: 4) {
                    Text("SAIKO").font(.caption.bold()).foregroundStyle(pink)
                    Text("Roast #\(context.attributes.batch)").font(.headline)
                }
                Spacer()
                clock(context.state.started).font(.title.bold()).multilineTextAlignment(.trailing)
            }
            .padding(16).foregroundStyle(.white)
            .activityBackgroundTint(Color(red: 0.13, green: 0.10, blue: 0.15))
            .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Label("Saiko", systemImage: "cup.and.saucer.fill").foregroundStyle(pink)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text("Roast #\(context.attributes.batch)")
                }
                DynamicIslandExpandedRegion(.bottom) {
                    clock(context.state.started).font(.largeTitle.bold()).multilineTextAlignment(.center)
                }
            } compactLeading: {
                Image(systemName: "cup.and.saucer.fill").foregroundStyle(pink)
            } compactTrailing: {
                clock(context.state.started).font(.caption.bold()).frame(width: 56)
            } minimal: {
                Image(systemName: "timer").foregroundStyle(pink)
            }
            .keylineTint(pink)
        }
    }
}
