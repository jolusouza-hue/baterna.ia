import AVFoundation
import UIKit
import WebKit

/// baterna.ia no iPhone: o painel do PC (pasta www dentro do app) numa tela cheia,
/// com o som tocado pelo próprio painel e as batidas chegando do Arduino por MIDI.
@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?

    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        // som mesmo com a chave do silencioso ligada, e com o menor atraso que o aparelho deixar
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
        try? session.setPreferredIOBufferDuration(0.005)
        try? session.setActive(true)
        application.isIdleTimerDisabled = true   // tela não apaga enquanto toca

        let w = UIWindow(frame: UIScreen.main.bounds)
        w.rootViewController = PanelViewController()
        w.makeKeyAndVisible()
        window = w
        return true
    }
}

/// Recebe as mensagens do JavaScript sem prender o controlador (evita vazamento de memória).
private final class WeakHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?
    init(_ target: WKScriptMessageHandler) { self.target = target }
    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.userContentController(c, didReceive: message)
    }
}

final class PanelViewController: UIViewController, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private static let port: UInt16 = 8777
    private var web: WKWebView!
    private var server: LocalServer?
    private let midi = MidiBridge()
    private var midiState: (Bool, String) = (false, "")
    private var loaded = false

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }
    override var preferredScreenEdgesDeferringSystemGestures: UIRectEdge { .all }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 0.05, green: 0.055, blue: 0.063, alpha: 1)

        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.userContentController.add(WeakHandler(self), name: "badrums")
        // avisa o painel que está dentro do app antes de qualquer script dele rodar
        config.userContentController.addUserScript(WKUserScript(source: "window.BADRUMS_APP = true; window.BADRUMS_NATIVE = true;",
                                                                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: view.bounds, configuration: config)
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.bounces = false
        web.isOpaque = false
        web.backgroundColor = view.backgroundColor
        web.navigationDelegate = self
        web.uiDelegate = self
        if #available(iOS 16.4, *) { web.isInspectable = true }
        view.addSubview(web)

        midi.onMessages = { [weak self] msgs in
            let list = msgs.map { "[\($0[0]),\($0[1]),\($0[2])]" }.joined(separator: ",")
            DispatchQueue.main.async {
                self?.web.evaluateJavaScript("window.badrumsMidi && [\(list)].forEach(function (m) { badrumsMidi(m); })", completionHandler: nil)
            }
        }
        midi.onStatus = { [weak self] on, name in
            self?.midiState = (on, name)
            self?.sendStatus()
        }
        midi.connectAll()

        guard let www = Bundle.main.url(forResource: "www", withExtension: nil),
              FileManager.default.fileExists(atPath: www.appendingPathComponent("index.html").path) else {
            web.loadHTMLString("""
                <body style="background:#0d0e10;color:#eceef1;font:18px -apple-system;padding:40px">
                <h2>Faltam os arquivos do painel</h2>
                <p>Este .ipa é só a casca. No PC rode <b>tools/montar_app.py --casca casca.ipa</b>
                e instale o <b>baterna.ia.ipa</b> que ele gera.</p></body>
                """, baseURL: nil)
            return
        }
        let s = LocalServer(root: www, port: PanelViewController.port)
        s.onReady = { [weak self] in self?.loadPanel() }
        server = s
        s.start()

        NotificationCenter.default.addObserver(forName: UIApplication.willEnterForegroundNotification, object: nil, queue: .main) { [weak self] _ in
            try? AVAudioSession.sharedInstance().setActive(true)
            self?.server?.ensureRunning()
            self?.midi.connectAll()
        }
    }

    private func loadPanel() {
        guard !loaded else { return }
        loaded = true
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(PanelViewController.port)/")!))
    }

    private func sendStatus() {
        let name = midiState.1.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "'", with: "\\'")
        DispatchQueue.main.async {
            self.web?.evaluateJavaScript("window.badrumsMidiStatus && badrumsMidiStatus(\(self.midiState.0), '\(name)')", completionHandler: nil)
        }
    }

    // mensagens do painel: {type: 'ready'} quando carregou, {type: 'sysex', bytes: [...]} para o Arduino
    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let type = body["type"] as? String else { return }
        if type == "ready" {
            sendStatus()
        } else if type == "sysex", let bytes = body["bytes"] as? [NSNumber] {
            midi.sendSysex(bytes.map { $0.uint8Value })
        }
    }

    // o processo do WebKit pode ser encerrado pelo iOS (memória): recarrega o painel
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.reload()
    }

    // links externos (YouTube etc.) abrem no Safari; o painel fica no app
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, action.targetFrame?.isMainFrame != false,
           let host = url.host, host != "127.0.0.1", url.scheme == "http" || url.scheme == "https",
           action.navigationType == .linkActivated {
            UIApplication.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { UIApplication.shared.open(url) }   // target=_blank
        return nil
    }

    // alert() / confirm() / prompt() do painel
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
        present(a, animated: true)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "Cancelar", style: .cancel) { _ in completionHandler(false) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
        present(a, animated: true)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let a = UIAlertController(title: nil, message: prompt, preferredStyle: .alert)
        a.addTextField { $0.text = defaultText }
        a.addAction(UIAlertAction(title: "Cancelar", style: .cancel) { _ in completionHandler(nil) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(a.textFields?.first?.text) })
        present(a, animated: true)
    }
}
