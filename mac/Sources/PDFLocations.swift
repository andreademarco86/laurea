import Foundation
import PDFKit

// Section, chapter, appendix, figure, table and algorithm references in reports and reviews ("§3.5", "Sections 2 and
// 4", "Fig. 7", "Table III", "Alg. 1"), and where each one is in the PDF, so they open the PDF like page references do.

enum LocationKind: String, Sendable {
    case section, figure, table, algorithm

    func title(_ id: String) -> String {
        switch self {
        case .section where isNamed(id): id
        case .section: id.first?.isLetter == true && id.count == 1 ? "App. \(id)" : "§\(id)"
        case .figure: "Fig. \(id)"
        case .table: "Table \(id)"
        case .algorithm: "Alg. \(id)"
        }
    }

    func name(_ id: String) -> String {
        switch self {
        case .section where isNamed(id): "the \(id) section"
        case .section: id.first?.isLetter == true && id.count == 1 ? "Appendix \(id)" : "Section \(id)"
        case .figure: "Figure \(id)"
        case .table: "Table \(id)"
        case .algorithm: "Algorithm \(id)"
        }
    }
}

/// A named section ("Results"), not a number, a roman numeral or an appendix letter.
private func isNamed(_ id: String) -> Bool { id.count > 1 && id.first?.isLetter == true && !id.allSatisfy("IVXL".contains) }

/// Unnumbered sections a reference may name, as in "(Methods, p. 12)" or "(Abstract, Table 3)".
let namedSections = ["Abstract", "Introduction", "Background", "Related Work", "Methods", "Method", "Methodology",
                     "Materials and Methods", "Data", "Observations", "Results", "Discussion", "Conclusions", "Conclusion",
                     "Summary", "Limitations", "Future Work"]

struct LocationReference: Hashable, Sendable {
    let kind: LocationKind
    let id: String
    /// Named sections match whatever their case or plural ("Method" and "Methods").
    var key: String {
        guard isNamed(id) else { return "\(kind.rawValue):\(id)" }
        var s = id.lowercased()
        if s.hasSuffix("s") { s.removeLast() }
        return "\(kind.rawValue):\(s)"
    }
    var title: String { kind.title(id) }
}

private let item = #"(?:\d+(?:\.\d+)*[a-z]?|[IVXL]{1,5}\b)"#
private let locationPattern = try? NSRegularExpression(
    pattern: #"(§§?|\bSections?\b|\bSecs?\.|\bChapters?\b|\bCh\.|\bFigs?\.|\bFigures?\b|\bTables?\b|\bAlgorithms?\b|\bAlgs?\.)\s*"#
        + "(\(item)(?:\\s*[-–]\\s*\(item))?(?:\\s*(?:,|and|&)\\s*\(item)(?:\\s*[-–]\\s*\(item))?)*)",
    options: [])
private let appendixPattern = try? NSRegularExpression(pattern: #"\bAppendix\s+([A-Z])\b"#, options: [])
private let bracketPattern = try? NSRegularExpression(pattern: #"\(([^()]{1,200})\)"#, options: [])
private let listItemPattern = try? NSRegularExpression(pattern: "([-–]\\s*)?(\(item))", options: [])

/// The section, figure, table and algorithm references in a comment, in order (the first of each range).
func locationRefs(in text: String) -> [LocationReference] {
    var out: [LocationReference] = []
    func add(_ kind: LocationKind, _ raw: String) {
        var id = raw.trimmingCharacters(in: .whitespaces)
        if kind == .figure || kind == .table, let last = id.last, last.isLowercase { id.removeLast() }  // Fig. 7a
        let r = LocationReference(kind: kind, id: id)
        if !id.isEmpty && !out.contains(r) { out.append(r) }
    }
    let ns = text as NSString
    for m in locationPattern?.matches(in: text, range: NSRange(location: 0, length: ns.length)) ?? [] {
        let word = ns.substring(with: m.range(at: 1)).lowercased()
        let kind: LocationKind = word.hasPrefix("fig") ? .figure : word.hasPrefix("tab") ? .table
            : word.hasPrefix("alg") ? .algorithm : .section
        let list = ns.substring(with: m.range(at: 2))
        let lns = list as NSString
        for part in listItemPattern?.matches(in: list, range: NSRange(location: 0, length: lns.length)) ?? [] {
            if part.range(at: 1).location != NSNotFound { continue }  // the end of a range
            let value = lns.substring(with: part.range(at: 2))
            // Roman numerals only for tables and sections ("Table III", "Section IV"), never a stray capital.
            if value.first?.isLetter == true && kind != .table && kind != .section { continue }
            if value.first?.isLetter == true && value.count == 1 && value != "I" && value != "V" && value != "X" { continue }
            add(kind, value)
        }
    }
    for m in appendixPattern?.matches(in: text, range: NSRange(location: 0, length: ns.length)) ?? [] {
        add(.section, ns.substring(with: m.range(at: 1)))
    }
    // Named sections only inside a bracketed list of locations, never in running prose.
    for m in bracketPattern?.matches(in: text, range: NSRange(location: 0, length: ns.length)) ?? [] {
        for part in ns.substring(with: m.range(at: 1)).components(separatedBy: CharacterSet(charactersIn: ",;")) {
            let name = part.trimmingCharacters(in: .whitespaces)
            if name.first?.isUppercase == true, namedSections.contains(where: { $0.caseInsensitiveCompare(name) == .orderedSame }) {
                add(.section, name)
            }
        }
    }
    return Array(out.prefix(4))
}

/// Where each section, appendix, figure, table and algorithm starts in a PDF: its bookmarks first, then headings and
/// captions found in the text. Contents pages and lists of figures are skipped (their lines end with a page number).
struct PDFIndex: Sendable {
    struct Place: Sendable, Hashable {
        /// The PDF page, counting from 0.
        let page: Int
        /// The heading or caption's opening words, highlighted when the page opens.
        let text: String
    }

    var places: [String: Place] = [:]
    /// Numbered headings found in the text, every occurrence, resolved in order once the whole PDF is read.
    private var candidates: [String: [Place]] = [:]
    /// Named sections already placed at a top-level heading, which a later subsection of the same name never replaces.
    private var namedTop: Set<String> = []

    func place(_ r: LocationReference) -> Place? { places[r.key] }

    static func build(url: URL) -> PDFIndex? {
        guard let doc = PDFDocument(url: url) else { return nil }
        var index = PDFIndex()
        if let root = doc.outlineRoot { index.walk(root, in: doc) }
        for i in 0..<doc.pageCount {
            guard let text = doc.page(at: i)?.string else { continue }
            let lines = text.components(separatedBy: .newlines)
            if Self.isContentsPage(lines) { continue }
            for (n, line) in lines.enumerated() {
                index.scan(line, next: n + 1 < lines.count ? lines[n + 1] : "", page: i)
            }
        }
        index.resolveSections()
        return index
    }

    /// A table of contents or a list of figures or tables: titled so, or with several entries that end in leader dots
    /// and a page number. Its entries would otherwise look like headings and captions.
    private static let leaderEntry = try! NSRegularExpression(pattern: #"(?:\.{2,}|…+|·{2,}|\s{2,})\s*\d{1,4}\s*$"#)
    private static func isContentsPage(_ lines: [String]) -> Bool {
        let titles: Set<String> = ["contents", "table of contents", "list of figures", "list of tables", "list of algorithms"]
        if lines.prefix(12).contains(where: { titles.contains($0.trimmingCharacters(in: .whitespaces).lowercased()) }) { return true }
        let entries = lines.filter { Self.match(Self.leaderEntry, $0) != nil }.count
        return entries >= 4
    }

    /// Choose each numbered section's heading: the first occurrence that comes no earlier than its parent's heading
    /// ("3" for "3.5") and its previous sibling's ("3.4"), so a stray line such as "3.5 GHz receivers" earlier in the
    /// text is passed over. Bookmarks, when the PDF has them, are kept as they are.
    private mutating func resolveSections() {
        func parts(_ k: String) -> [Int] { k.split(separator: ".").compactMap { Int($0) } }
        let keys = candidates.keys.filter { $0.first?.isNumber == true }.sorted { parts($0).lexicographicallyPrecedes(parts($1)) }
        var chosen: [String: Int] = [:]
        for k in keys {
            let key = LocationReference(kind: .section, id: k).key
            if let known = places[key] { chosen[k] = known.page; continue }
            let p = parts(k)
            var earliest = 0
            if p.count > 1, let parent = chosen[p.dropLast().map(String.init).joined(separator: ".")] { earliest = max(earliest, parent) }
            if let last = p.last, last > 1,
               let sibling = chosen[(p.dropLast() + [last - 1]).map(String.init).joined(separator: ".")] { earliest = max(earliest, sibling) }
            let options = candidates[k] ?? []
            if let pick = options.first(where: { $0.page >= earliest }) ?? options.first {
                places[key] = pick
                chosen[k] = pick.page
            }
        }
        for (k, options) in candidates where k.first?.isNumber != true {  // roman numerals: the first occurrence
            let key = LocationReference(kind: .section, id: k).key
            if places[key] == nil, let first = options.first { places[key] = first }
        }
    }

    private mutating func set(_ kind: LocationKind, _ id: String, page: Int, text: String) {
        let key = LocationReference(kind: kind, id: id).key
        if places[key] == nil { places[key] = Place(page: page, text: Self.opening(text)) }
    }

    /// The first words of a heading or caption: enough to find it on the page, short enough to match exactly.
    private static func opening(_ text: String) -> String {
        text.split(whereSeparator: \.isWhitespace).prefix(7).joined(separator: " ")
    }

    private mutating func walk(_ item: PDFOutline, in doc: PDFDocument) {
        for i in 0..<item.numberOfChildren {
            guard let child = item.child(at: i) else { continue }
            if let label = child.label?.trimmingCharacters(in: .whitespaces), let page = child.destination?.page {
                let p = doc.index(for: page)
                if namedSections.contains(where: { $0.caseInsensitiveCompare(label) == .orderedSame }) {
                    set(.section, label, page: p, text: label)
                } else if let m = Self.match(Self.outlineHeading, label) {
                    set(.section, m[0], page: p, text: label)
                } else if let m = Self.match(Self.appendixHeading, label) {
                    set(.section, m[0], page: p, text: label)
                }
            }
            walk(child, in: doc)
        }
    }

    private mutating func scan(_ raw: String, next: String, page: Int) {
        let line = raw.trimmingCharacters(in: .whitespaces)
        guard line.count >= 2, line.count <= 160 else { return }
        // Contents pages and lists of figures and tables: entries end with a page number.
        if line.range(of: #"(\.{3,}|\s)\d{1,4}$"#, options: .regularExpression) != nil { return }
        if let m = Self.match(Self.figureCaption, line) { set(.figure, m[0], page: page, text: line); return }
        if let m = Self.match(Self.tableCaption, line) { set(.table, m[0], page: page, text: line); return }
        if let m = Self.match(Self.algorithmCaption, line) { set(.algorithm, m[0], page: page, text: line); return }
        if let m = Self.match(Self.appendixHeading, line) { set(.section, m[0], page: page, text: line); return }
        if let m = Self.match(Self.chapterAlone, line) {  // "Chapter 4", with its title on the next line
            set(.section, m[0], page: page, text: line); return
        }
        if namedSections.contains(where: { $0.caseInsensitiveCompare(line) == .orderedSame }) {
            let key = LocationReference(kind: .section, id: line).key  // an unnumbered heading: "Results"
            if places[key] == nil || !namedTop.contains(key) { places[key] = Place(page: page, text: line); namedTop.insert(key) }
            return
        }
        if let m = Self.match(Self.heading, line) {
            let title = m[1]
            // "4.6 MB (binary)" or "3.5 GHz receivers": a measurement, not a heading.
            let first = title.split(whereSeparator: { $0.isWhitespace || $0 == "," || $0 == ")" }).first.map(String.init) ?? ""
            if Self.units.contains(first) { return }
            let words = title.split(whereSeparator: \.isWhitespace).count
            // A heading is short, has no closing full stop and is not a sentence from a numbered list.
            guard words <= 12, !title.hasSuffix("."), !title.hasSuffix(","), !title.hasSuffix(":") else { return }
            if let top = Int(m[0].split(separator: ".").first ?? ""), top > 40 { return }
            candidates[m[0], default: []].append(Place(page: page, text: Self.opening(line)))
            if namedSections.contains(where: { $0.caseInsensitiveCompare(title) == .orderedSame }) {
                // "6 Conclusion" also answers to "Conclusion", ahead of a subsection such as "2.7 Conclusion".
                let key = LocationReference(kind: .section, id: title).key
                let top = !m[0].contains(".")
                if places[key] == nil || (top && !namedTop.contains(key)) {
                    places[key] = Place(page: page, text: Self.opening(line))
                    if top { namedTop.insert(key) }
                }
            }
        }
    }

    private static let units: Set<String> = ["MB", "GB", "KB", "TB", "GHz", "MHz", "Hz", "W", "kW", "MW", "K", "V", "A",
                                              "dB", "dBm", "Jy", "GeV", "MeV", "TeV", "PB", "Gb", "Mb", "GFLOPS", "TFLOPS",
                                              "FPS", "M", "G", "T", "B"]

    // Line patterns. Captures: the number (and, for headings, the title). A caption's number is followed by
    // punctuation or a capitalised word ("Fig. 1 Full architecture"); a mention in the text is not ("Fig. 1 shows").
    private static let heading = try! NSRegularExpression(
        pattern: #"^(?:(?:Chapter|CHAPTER|Section|SECTION)\s+)?(\d{1,2}(?:\.\d{1,2}){0,3}(?!\.?\d)|[IVX]{1,5}(?=\.))\.?\s+(\p{Lu}.*)$"#)
    private static let outlineHeading = try! NSRegularExpression(
        pattern: #"^(?:(?:Chapter|CHAPTER|Section|SECTION)\s+)?(\d{1,2}(?:\.\d{1,2}){0,3}|[IVX]{1,5}(?=\.))\.?(?:\s|:|$)"#)
    private static let chapterAlone = try! NSRegularExpression(pattern: #"^(?:Chapter|CHAPTER)\s+(\d{1,2})\s*$"#)
    private static let appendixHeading = try! NSRegularExpression(pattern: #"^(?:Appendix|APPENDIX)\s+([A-Z])\b"#)
    private static let figureCaption = try! NSRegularExpression(
        pattern: #"^(?:Fig\.?|Figure|FIGURE|FIG\.?)\s*(\d+(?:\.\d+)?)(?!\.?\d)[a-z]?\s*(?:[.:|]|\s\p{Lu})"#)
    private static let tableCaption = try! NSRegularExpression(
        pattern: #"^(?:Table|TABLE)\s+(\d+(?:\.\d+)?(?!\.?\d)|[IVXL]{1,5})\s*(?:[.:|]|\s\p{Lu}|$)"#)
    private static let algorithmCaption = try! NSRegularExpression(pattern: #"^Algorithm\s+(\d+(?:\.\d+)?(?!\.?\d))\s*(?:[.:]|\s\p{Lu}|$)"#)

    private static func match(_ re: NSRegularExpression, _ s: String) -> [String]? {
        let ns = s as NSString
        guard let m = re.firstMatch(in: s, range: NSRange(location: 0, length: ns.length)) else { return nil }
        return (1..<m.numberOfRanges).map { m.range(at: $0).location == NSNotFound ? "" : ns.substring(with: m.range(at: $0)) }
    }
}
