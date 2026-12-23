import Foundation
import Network

/// Servidor HTTP mínimo, só para o próprio app (127.0.0.1): entrega os arquivos da pasta www
/// (painel, kits, cenários, músicas). Com endereço http:// normal o painel funciona igual ao do PC:
/// fetch('/sounds/...'), áudio com Range (pular para um trecho da música), localStorage guardado.
final class LocalServer {
    let root: URL
    let port: UInt16
    var onReady: (() -> Void)?
    private var listener: NWListener?
    private let queue = DispatchQueue(label: "badrums.http", qos: .userInitiated, attributes: .concurrent)

    init(root: URL, port: UInt16) {
        self.root = root.standardizedFileURL
        self.port = port
    }

    func start() {
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        params.requiredLocalEndpoint = NWEndpoint.hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!)
        guard let l = try? NWListener(using: params) else {
            retry()
            return
        }
        l.stateUpdateHandler = { [weak self] state in
            switch state {
            case .ready:
                DispatchQueue.main.async { self?.onReady?() }
            case .failed:
                l.cancel()
                self?.retry()
            default:
                break
            }
        }
        l.newConnectionHandler = { [weak self] conn in self?.accept(conn) }
        l.start(queue: queue)
        listener = l
    }

    /// Volta do segundo plano: o iOS pode ter derrubado o servidor.
    func ensureRunning() {
        if listener == nil || listener?.state != .ready {
            listener?.cancel()
            listener = nil
            start()
        }
    }

    private func retry() {
        listener = nil
        queue.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.start() }
    }

    private func accept(_ conn: NWConnection) {
        conn.start(queue: queue)
        receive(conn, buffer: Data())
    }

    private func receive(_ conn: NWConnection, buffer: Data) {
        conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, done, error in
            guard let self = self else { return }
            var buf = buffer
            if let data = data { buf.append(data) }
            if let end = buf.range(of: Data("\r\n\r\n".utf8)) {
                let head = String(decoding: buf[buf.startIndex..<end.lowerBound], as: UTF8.self)
                self.respond(conn, head: head)
            } else if done || error != nil || buf.count > 65536 {
                conn.cancel()
            } else {
                self.receive(conn, buffer: buf)
            }
        }
    }

    private static let types: [String: String] = [
        "html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "json": "application/json",
        "css": "text/css", "wav": "audio/wav", "m4a": "audio/mp4", "ogg": "audio/ogg", "mp3": "audio/mpeg",
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "svg": "image/svg+xml",
        "hdr": "application/octet-stream", "woff2": "font/woff2",
    ]

    private func respond(_ conn: NWConnection, head: String) {
        let lines = head.components(separatedBy: "\r\n")
        let first = lines.first?.split(separator: " ") ?? []
        guard first.count >= 2 else { conn.cancel(); return }
        let method = String(first[0])
        var path = String(first[1])
        if let cut = path.firstIndex(where: { $0 == "?" || $0 == "#" }) { path = String(path[..<cut]) }
        path = path.removingPercentEncoding ?? path
        if path == "/" { path = "/index.html" }
        var range: String?
        for line in lines.dropFirst() {
            let kv = line.split(separator: ":", maxSplits: 1)
            if kv.count == 2 && kv[0].lowercased() == "range" {
                range = kv[1].trimmingCharacters(in: .whitespaces)
            }
        }

        let file = root.appendingPathComponent(String(path.drop(while: { $0 == "/" }))).standardizedFileURL
        guard method == "GET" || method == "HEAD",
              file.path.hasPrefix(root.path + "/"),
              let attrs = try? FileManager.default.attributesOfItem(atPath: file.path),
              (attrs[.type] as? FileAttributeType) == .typeRegular,
              let size = (attrs[.size] as? NSNumber)?.int64Value else {
            send(conn, status: "404 Not Found", headers: ["Content-Type": "text/plain"], body: Data("nao encontrado".utf8))
            return
        }

        var start: Int64 = 0
        var end: Int64 = size - 1
        var status = "200 OK"
        var headers: [String: String] = [
            "Content-Type": LocalServer.types[file.pathExtension.lowercased()] ?? "application/octet-stream",
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
        ]
        if let r = range, r.hasPrefix("bytes=") {
            let spec = r.dropFirst(6).split(separator: ",").first.map(String.init) ?? ""
            let ab = spec.split(separator: "-", omittingEmptySubsequences: false).map(String.init)
            if ab.count == 2 {
                if ab[0].isEmpty, let n = Int64(ab[1]) {
                    start = max(0, size - n)
                } else if let a = Int64(ab[0]) {
                    start = a
                    if let b = Int64(ab[1]) { end = min(b, size - 1) }
                }
            }
            if size == 0 || start > end || start >= size {
                send(conn, status: "416 Range Not Satisfiable", headers: ["Content-Range": "bytes */\(size)"], body: Data())
                return
            }
            status = "206 Partial Content"
            headers["Content-Range"] = "bytes \(start)-\(end)/\(size)"
        }
        let length = size == 0 ? 0 : end - start + 1
        var body = Data()
        if method == "GET" && length > 0, let fh = try? FileHandle(forReadingFrom: file) {
            fh.seek(toFileOffset: UInt64(start))
            body = fh.readData(ofLength: Int(length))
            fh.closeFile()
        }
        headers["Content-Length"] = String(length)
        send(conn, status: status, headers: headers, body: method == "HEAD" ? Data() : body, contentLength: true)
    }

    private func send(_ conn: NWConnection, status: String, headers: [String: String], body: Data, contentLength: Bool = false) {
        var h = headers
        if !contentLength { h["Content-Length"] = String(body.count) }
        h["Connection"] = "keep-alive"
        var text = "HTTP/1.1 \(status)\r\n"
        for (k, v) in h { text += "\(k): \(v)\r\n" }
        text += "\r\n"
        var out = Data(text.utf8)
        out.append(body)
        conn.send(content: out, completion: .contentProcessed { [weak self] error in
            if error != nil {
                conn.cancel()
            } else {
                self?.receive(conn, buffer: Data())   // mesma conexão, próximo pedido
            }
        })
    }
}
