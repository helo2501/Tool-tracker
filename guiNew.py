"""
Instructions:
1. Install dependencies: pip install nicegui pyserial
2. Upload rfid_scanner.ino to the Arduino Uno (close Arduino Serial Monitor afterward)
3. Run the app: python guiNew.py
The app opens at http://localhost:8080 and auto-connects to the Arduino over USB.
Set ARDUINO_PORT below (e.g. "COM3") to override automatic port detection.
"""

import os
from nicegui import app, ui
from AccessController import AccessController
from AccessPoint import AccessPoint
from User import Trainee, CertifiedTechnician, Admin
from SerialBridge import SerialBridge

DATA_FILE = "data.json"
ARDUINO_PORT = None

controller = AccessController()
if os.path.exists(DATA_FILE):
    controller.loadData(DATA_FILE)

bridge = SerialBridge(port=ARDUINO_PORT, baudRate=9600)

ACCESS_POINTS = {
    "Front door": AccessPoint("Front door", 1),
    "Workshop floor": AccessPoint("Workshop floor", 2),
    "Tool cage": AccessPoint("Tool cage", 3),
}

USER_TYPES = {
    "Trainee": Trainee,
    "Certified technician": CertifiedTechnician,
    "Admin": Admin,
}
LEVEL_NAMES = {1: "Trainee", 2: "Certified technician", 3: "Admin"}

RESULT_STYLE = {
    "Granted": ("#1F7A4D", "Access granted"),
    "Denied": ("#B3261E", "Access denied"),
    "Waiting": ("#B7791F", "Supervisor needed"),
}
IDLE_COLOR = "#5B6773"

ui.add_head_html(
    '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">'
    "<style>body{font-family:'IBM Plex Sans',system-ui,sans-serif;background:#E9EDF0;}</style>"
)
ui.colors(primary="#1D2733")

def updateBridgeStatus():
    if bridge.isConnected():
        bridgeLabel.text = f"Arduino: {bridge.getPort()}"
    else:
        bridgeLabel.text = "Arduino: Disconnected"

def reconnectBridge():
    if bridge.connect(ARDUINO_PORT):
        ui.notify(f"Connected to Arduino on {bridge.getPort()}", type="positive")
    else:
        ui.notify(bridge.getLastError() or "Could not find Arduino", type="warning")
    updateBridgeStatus()

def showResult(result, detail):
    color, title = RESULT_STYLE[result]
    resultCard.style(f"background:{color}")
    resultTitle.text = title
    resultDetail.text = detail

def doTap():
    rawId = cardInput.value.strip()
    if not rawId:
        ui.notify("Scan or type a card ID first", type="warning")
        return

    accessPoint = ACCESS_POINTS[pointSelect.value]
    supRawId = supInput.value.strip() or None

    result = controller.tap(rawId, accessPoint, supRawId)

    user = controller.find(rawId)
    if user is None:
        detail = "This card is not registered"
        lcdDetail = "Unknown card"
    elif result == "Waiting":
        detail = f"{user.name} is a trainee. Tap a supervisor card, then check again."
        lcdDetail = "Tap Sup. Card..."
    elif result == "Granted":
        detail = f"{user.name} at {pointSelect.value}"
        lcdDetail = user.name
    else:
        detail = f"{user.name} cannot enter {pointSelect.value}"
        lcdDetail = user.name

    showResult(result, detail)
    bridge.sendResult(result, lcdDetail)
    controller.saveData(DATA_FILE)
    refreshTables()

    if result == "Waiting":
        supInput.run_method("focus")
    else:
        cardInput.value = ""
        supInput.value = ""
        cardInput.run_method("focus")

def doAddUser():
    name = nameInput.value.strip()
    rawId = newIdInput.value.strip()
    if not name or not rawId:
        ui.notify("Enter a name and a card ID", type="warning")
        return
    if controller.find(rawId) is not None:
        ui.notify("That card is already registered", type="negative")
        return
    userClass = USER_TYPES[typeSelect.value]
    controller.addUser(userClass(name, rawId))
    controller.saveData(DATA_FILE)

    bridge.sendInfo("User Added", name)
    nameInput.value = ""
    newIdInput.value = ""
    refreshTables()
    ui.notify(f"{name} added", type="positive")

def handleArduinoCard(uid):
    if panels.value == "users":
        newIdInput.value = uid
        bridge.sendInfo("Card Captured", f"ID {uid}"[:16])
        ui.notify(f"Scanned card {uid} — enter a name and click Add user", type="info")
        nameInput.run_method("focus")
        return

    if cardInput.value.strip():
        supInput.value = uid
    else:
        cardInput.value = uid
    doTap()

def pollArduino():
    wasConnected = bridge.isConnected()
    packets = bridge.pollPackets()
    if wasConnected != bridge.isConnected():
        updateBridgeStatus()

    for pkt in packets:
        pktType = pkt["Type"]
        fields = pkt["Fields"]
        if pktType == "CARD" and fields:
            handleArduinoCard(fields[0])
        elif pktType == "STATUS" and fields and fields[0] == "READY":
            updateBridgeStatus()
        elif pktType == "TIP" and fields:
            ui.notify(f"Arduino LCD tip: {fields[0]}", type="warning")

def refreshTables():
    userTable.rows = [
        {"name": u.name, "role": LEVEL_NAMES[u.getLevel()]}
        for u in controller.UserList
    ]
    userTable.update()

    logTable.rows = [
        {
            "id": i,
            "time": e["Time"][:19],
            "user": e["User"] or "Unknown card",
            "level": f"Level {e['AccessPoint']}",
            "result": e["Result"],
            "sup": e["Supervisor"] or "",
        }
        for i, e in enumerate(reversed(controller.LogList))
    ]
    logTable.update()

with ui.header().classes("items-center justify-between px-6 py-3"):
    ui.label("Workshop access").classes("text-xl font-semibold")
    with ui.row().classes("items-center gap-3"):
        bridgeLabel = ui.label("").classes("text-sm text-gray-200")
        ui.button("Reconnect USB", on_click=reconnectBridge).props("flat dense text-color=white")

with ui.column().classes("w-full max-w-3xl mx-auto p-4 gap-4"):
    with ui.tabs().classes("w-full") as tabs:
        ui.tab("tap", label="Tap")
        ui.tab("users", label="Users")
        ui.tab("log", label="Log")

    startTab = "tap" if controller.UserList else "users"

    with ui.tab_panels(tabs, value=startTab).classes("w-full bg-transparent") as panels:
        with ui.tab_panel("tap").classes("p-0 gap-4"):
            resultCard = ui.card().classes("w-full items-center py-10").style(f"background:{IDLE_COLOR}")
            with resultCard:
                resultTitle = ui.label("Ready").classes("text-4xl font-semibold text-white")
                resultDetail = ui.label("Scan a card to begin").classes("text-white text-lg")

            with ui.card().classes("w-full gap-3"):
                pointSelect = ui.select(list(ACCESS_POINTS), value="Front door", label="Access point").classes("w-full")
                cardInput = ui.input("Card ID").classes("w-full")
                cardInput.on("keydown.enter", doTap)
                supInput = ui.input("Supervisor card ID (only needed for trainees)").classes("w-full")
                supInput.on("keydown.enter", doTap)
                ui.button("Check access", on_click=doTap).classes("w-full")

        with ui.tab_panel("users").classes("p-0 gap-4"):
            with ui.card().classes("w-full gap-3"):
                ui.label("Add user").classes("text-lg font-medium")
                nameInput = ui.input("Name").classes("w-full")
                newIdInput = ui.input("Card ID").classes("w-full")
                typeSelect = ui.select(list(USER_TYPES), value="Trainee", label="Role").classes("w-full")
                ui.button("Add user", on_click=doAddUser).classes("w-full")

            userTable = ui.table(
                columns=[
                    {"name": "name", "label": "Name", "field": "name", "align": "left"},
                    {"name": "role", "label": "Role", "field": "role", "align": "left"},
                ],
                rows=[],
                row_key="name",
            ).classes("w-full")
            userTable.add_slot("no-data", "No users yet. Add one above.")

        with ui.tab_panel("log").classes("p-0"):
            logTable = ui.table(
                columns=[
                    {"name": "time", "label": "Time", "field": "time", "align": "left"},
                    {"name": "user", "label": "User", "field": "user", "align": "left"},
                    {"name": "level", "label": "Required", "field": "level", "align": "left"},
                    {"name": "result", "label": "Result", "field": "result", "align": "left"},
                    {"name": "sup", "label": "Supervisor", "field": "sup", "align": "left"},
                ],
                rows=[],
                row_key="id",
                pagination=10,
            ).classes("w-full")
            logTable.add_slot("no-data", "No taps yet.")

    refreshTables()
    updateBridgeStatus()

ui.timer(0.15, pollArduino)
app.on_shutdown(bridge.close)

ui.run(title="Workshop access", port=8080, reload=False)
