import SwiftUI

@main
struct NinebotGT3DApp: App {
    @StateObject private var bluetooth = ScooterBluetooth()

    var body: some Scene {
        WindowGroup {
            ContentView(bluetooth: bluetooth)
                .preferredColorScheme(.dark)
        }
    }
}
