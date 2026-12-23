import CoreMIDI
import Foundation

/// Ponte MIDI: o Arduino (pelo cabo USB-C) aparece no iPhone como instrumento MIDI.
/// Entrada: cada nota/CC vira [status, dado1, dado2] para o painel.
/// Saída: os ajustes do painel vão para o Arduino como SysEx (F0 7D "SET ..." F7).
final class MidiBridge {
    var onMessages: (([[UInt8]]) -> Void)?
    var onStatus: ((Bool, String) -> Void)?
    private var client = MIDIClientRef()
    private var inPort = MIDIPortRef()
    private var outPort = MIDIPortRef()
    private var connected: [MIDIEndpointRef] = []

    init() {
        MIDIClientCreateWithBlock("baterna.ia" as CFString, &client) { [weak self] notification in
            if notification.pointee.messageID == .msgSetupChanged {
                DispatchQueue.main.async { self?.connectAll() }
            }
        }
        MIDIInputPortCreateWithProtocol(client, "baterna.ia entrada" as CFString, ._1_0, &inPort) { [weak self] list, _ in
            self?.receive(list)
        }
        MIDIOutputPortCreate(client, "baterna.ia saida" as CFString, &outPort)
        connectAll()
    }

    private static func name(of obj: MIDIObjectRef) -> String {
        var cf: Unmanaged<CFString>?
        if MIDIObjectGetStringProperty(obj, kMIDIPropertyDisplayName, &cf) == noErr, let s = cf?.takeRetainedValue() {
            return s as String
        }
        return "MIDI"
    }

    /// Liga em todas as entradas MIDI (chamado no início e sempre que algo é plugado ou tirado).
    func connectAll() {
        for src in connected { MIDIPortDisconnectSource(inPort, src) }
        connected = []
        var names: [String] = []
        for i in 0..<MIDIGetNumberOfSources() {
            let src = MIDIGetSource(i)
            if MIDIPortConnectSource(inPort, src, nil) == noErr {
                connected.append(src)
                let n = MidiBridge.name(of: src)
                if !n.localizedCaseInsensitiveContains("session") { names.append(n) }   // "Network Session" sempre existe
            }
        }
        onStatus?(!names.isEmpty, names.joined(separator: ", "))
    }

    // Universal MIDI Packet, protocolo MIDI 1.0: mensagem de canal = 1 palavra (tipo 2)
    private static let umpWords: [Int] = [1, 1, 1, 2, 2, 4, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4]

    private func receive(_ list: UnsafePointer<MIDIEventList>) {
        var msgs: [[UInt8]] = []
        for packet in list.unsafeSequence() {
            let count = Int(packet.pointee.wordCount)
            withUnsafeBytes(of: packet.pointee.words) { raw in
                let words = raw.bindMemory(to: UInt32.self)
                var i = 0
                while i < count && i < words.count {
                    let w = words[i]
                    let type = Int(w >> 28)
                    if type == 2 {
                        msgs.append([UInt8((w >> 16) & 0xFF), UInt8((w >> 8) & 0x7F), UInt8(w & 0x7F)])
                    }
                    i += MidiBridge.umpWords[type]
                }
            }
        }
        if !msgs.isEmpty { onMessages?(msgs) }
    }

    /// Manda um SysEx (com ou sem F0/F7 nas pontas) para todos os destinos MIDI.
    func sendSysex(_ bytes: [UInt8]) {
        var data = bytes
        if data.first == 0xF0 { data.removeFirst() }
        if data.last == 0xF7 { data.removeLast() }
        // SysEx de 7 bits no formato UMP: pedaços de até 6 bytes, 2 palavras cada
        var chunks: [[UInt8]] = []
        var at = 0
        repeat {
            chunks.append(Array(data[at..<min(at + 6, data.count)]))
            at += 6
        } while at < data.count
        let size = 4096
        let raw = UnsafeMutableRawPointer.allocate(byteCount: size, alignment: 8)
        defer { raw.deallocate() }
        let list = raw.bindMemory(to: MIDIEventList.self, capacity: 1)
        var packet = MIDIEventListInit(list, ._1_0)
        for (i, c) in chunks.enumerated() {
            let st: UInt32 = chunks.count == 1 ? 0 : i == 0 ? 1 : i == chunks.count - 1 ? 3 : 2
            let b = c.map(UInt32.init) + Array(repeating: UInt32(0), count: 6 - c.count)
            var words: [UInt32] = [
                (0x3 << 28) | (st << 20) | (UInt32(c.count) << 16) | (b[0] << 8) | b[1],
                (b[2] << 24) | (b[3] << 16) | (b[4] << 8) | b[5],
            ]
            let next: UnsafeMutablePointer<MIDIEventPacket>? = MIDIEventListAdd(list, size, packet, 0, 2, &words)
            guard let n = next else { break }
            packet = n
        }
        for i in 0..<MIDIGetNumberOfDestinations() {
            MIDISendEventList(outPort, MIDIGetDestination(i), list)
        }
    }
}
