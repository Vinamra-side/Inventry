import SwiftUI
import WebKit
import ActivityKit

private struct Snapshot: Decodable {
    struct Batch: Decodable {
        let id: Int
        let start: Int
    }
    let branch: String
    let now: Int
    let batches: [Batch]
}

@MainActor
final class TimerBrowser: NSObject, ObservableObject, WKNavigationDelegate {
    private let home = URL(string: "https://saiko-inventory.vercel.app/")!
    private let script = Bundle.main.url(forResource: "Snapshot", withExtension: "js")
        .flatMap { try? String(contentsOf: $0, encoding: .utf8) }
    let web = WKWebView()
    @Published var problem: String?
    private var revision = 0

    override init() {
        super.init()
        web.navigationDelegate = self
        web.load(URLRequest(url: home))
    }

    private func trusted(_ url: URL?) -> Bool {
        url?.scheme == "https" && url?.host == home.host && (url?.port ?? 443) == 443
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(trusted(action.request.url) ? .allow : .cancel)
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        revision += 1
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled {
            problem = "Unable to connect. Check your connection and reopen Saiko."
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        sync(refresh: false)
    }

    func sync(refresh: Bool) {
        guard trusted(web.url), !web.isLoading || !refresh else { return }
        revision += 1
        let version = revision
        Task { [weak self] in
            guard let self, self.revision == version else { return }
            if self.web.url?.path == "/login" {
                await self.stopAll()
                return
            }
            guard let script = self.script else {
                self.problem = "Timer component missing. Check the app build."
                return
            }
            do {
                let result = try await self.web.callAsyncJavaScript(script,
                    arguments: ["refresh": refresh], in: nil, contentWorld: .defaultClient)
                guard version == self.revision, let text = result as? String else { return }
                if text == "logout" {
                    await self.stopAll()
                    return
                }
                let snapshot = try JSONDecoder().decode(Snapshot.self, from: Data(text.utf8))
                await self.apply(snapshot, version: version)
            } catch {
                if version == self.revision && !Activity<Roast>.activities.isEmpty {
                    self.problem = "Timer sync failed. Reopen Roasting to check this batch."
                }
            }
        }
    }

    private func stopAll() async {
        for activity in Activity<Roast>.activities {
            await activity.end(nil, dismissalPolicy: .immediate)
        }
    }

    private func apply(_ snapshot: Snapshot, version: Int) async {
        var existing = Set<Int>()
        for activity in Activity<Roast>.activities {
            guard version == revision else { return }
            let info = activity.attributes
            guard info.location == snapshot.branch else { continue }
            if snapshot.batches.contains(where: { $0.id == info.batch && $0.start == info.epoch }) {
                existing.insert(info.batch)
            } else {
                await activity.end(nil, dismissalPolicy: .immediate)
            }
        }
        for batch in snapshot.batches where !existing.contains(batch.id) {
            guard version == revision, UIApplication.shared.applicationState == .active else { return }
            guard ActivityAuthorizationInfo().areActivitiesEnabled else {
                problem = "Allow Live Activities for Saiko Timer in iPhone Settings."
                return
            }
            let attributes = Roast(batch: batch.id, location: snapshot.branch, epoch: batch.start)
            let start = Date().addingTimeInterval(-Double(snapshot.now - batch.start))
            do {
                _ = try Activity<Roast>.request(attributes: attributes,
                    content: ActivityContent(state: Roast.ContentState(started: start), staleDate: nil),
                    pushType: nil)
            } catch {
                problem = "iOS could not start a Live Activity. Check Live Activities in Settings and reopen Roasting."
            }
        }
    }
}

private struct Browser: UIViewRepresentable {
    let web: WKWebView
    func makeUIView(context: Context) -> WKWebView { web }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

@main
struct SaikoApp: App {
    @StateObject private var browser = TimerBrowser()
    @Environment(\.scenePhase) private var phase
    var body: some Scene {
        WindowGroup {
            Browser(web: browser.web)
                .onChange(of: phase) { state in
                    if state == .active { browser.sync(refresh: true) }
                }
                .alert("Saiko Timer", isPresented: Binding(
                    get: { browser.problem != nil },
                    set: { if !$0 { browser.problem = nil } }
                )) {
                    Button("OK") { browser.problem = nil }
                } message: { Text(browser.problem ?? "") }
        }
    }
}
