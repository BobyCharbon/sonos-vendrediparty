import XCTest

/// Numéros de la base de TEST qui ont un code SMS FIXE (Auth › sms_test_otp, relu le 16.12.2026) : leur demander un code
/// n'envoie jamais de vrai SMS. 0790000005 et 0790000008 n'en ont PAS (un code demandé partirait par SMS). Un numéro
/// ajouté ou retiré dans Auth se reporte ici. Les recettes qui se connectent refusent tout autre numéro AVANT de le taper.
enum TestPhones {
    private static let singles: [String] = ["001", "002", "003", "004", "006", "007", "501"]
    private static let ranges: [ClosedRange<Int>] = [101...117, 201...210, 301...304, 401...404]
    static let allowed: Set<String> = {
        var all = Set(singles.map { "0790000" + $0 })
        for range in ranges { for n in range { all.insert("0790000\(n)") } }
        return all
    }()

    /// Le numéro tel qu'il est tapé (« 0790000301 ») ; faux (et l'échec dit pourquoi) s'il n'a pas de code fixe.
    static func check(_ phone: String, file: StaticString = #filePath, line: UInt = #line) -> Bool {
        if allowed.contains(phone) { return true }
        XCTFail("« \(phone) » n'est pas un numéro de test à code fixe (TestPhones) : aucun code demandé, jamais de vrai SMS.",
                file: file, line: line)
        return false
    }
}
