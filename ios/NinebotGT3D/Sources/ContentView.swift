import SwiftUI

struct ContentView: View {
    @ObservedObject var bluetooth: ScooterBluetooth

    var body: some View {
        NavigationStack {
            List {
                Section("Connection") {
                    Text(bluetooth.state)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                    HStack {
                        Button(bluetooth.isScanning ? "Scanning…" : "Scan nearby") {
                            bluetooth.scan()
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(bluetooth.isScanning)
                        Button("Disconnect", role: .destructive) {
                            bluetooth.disconnect()
                        }
                        .buttonStyle(.bordered)
                    }
                }

                Section("Nearby BLE devices") {
                    if bluetooth.devices.isEmpty {
                        Text("Turn on the scooter, then scan.")
                            .foregroundStyle(.secondary)
                    }
                    ForEach(bluetooth.devices) { device in
                        HStack {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(device.name).fontWeight(.semibold)
                                Text("\(device.rssi) dBm · \(device.id.uuidString)")
                                    .font(.caption2).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Button("Connect") { bluetooth.connect(device) }
                                .buttonStyle(.bordered)
                        }
                    }
                }

                Section("GATT characteristics · read-only") {
                    if bluetooth.characteristics.isEmpty {
                        Text("Connect to a device to inspect its readable characteristics.")
                            .foregroundStyle(.secondary)
                    }
                    ForEach(bluetooth.characteristics) { item in
                        VStack(alignment: .leading, spacing: 5) {
                            Text(item.uuid).font(.system(.caption, design: .monospaced))
                            Text("Service \(item.serviceUUID) · \(item.properties)")
                                .font(.caption2).foregroundStyle(.secondary)
                            Text(item.value).font(.subheadline).textSelection(.enabled)
                        }
                        .padding(.vertical, 3)
                    }
                }
            }
            .navigationTitle("Ninebot GT3D")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Text("READ ONLY").font(.caption2).fontWeight(.bold).foregroundStyle(.green)
                }
            }
        }
    }
}
