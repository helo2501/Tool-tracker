# RFID-Based Access & Tool Tracking System

Python OOP project (student project, CS/AI-ML). A security system for a workshop/lab
that restricts access to machines and logs tool checkouts.

## Goal
A desktop app that simulates a card-tap security system. A person "taps" a card at a
door or machine, the app decides whether they get in, and everything is logged.
There is no hardware yet, so the card reader and lock are simulated in software.
Real hardware (Arduino Uno + MFRC522 reader + servo as the lock, connected to Python
over USB with pyserial) comes later, after the software works.

## Rules for helping me
- Language is Python.
- When I'm close to a solution, let me try coding it myself before showing the answer.
- For code changes, give exact find/replace blocks with surrounding context, or a full
  file replacement if many parts change at once.
- Flag anything that is outside what my course has taught.
- The existing code is the source of truth. If the README and the code disagree,
  the README gets corrected, not the code.

## Conventions
- Higher level number = more power (Trainee 1, CertifiedTechnician 2, Admin 3).
- Access results are the exact strings "Granted", "Denied", "Waiting".
- Method names are camelCase (some start with a capital, e.g. AuthorizeAccess, Using, Left).
- Private attributes use double underscore (e.g. __Id, __level, __reqLevel) and are read
  through getters.

## File layout
```
rfid_system/
├── User.py              # User, Trainee, CertifiedTechnician, Admin
├── Equipment.py         # Equipment, Consumable, PowerTool
├── AccessPoint.py       # AccessPoint
├── AccessController.py  # AccessController
├── main.py              # test code
└── README.md
```
Imports use the file name without .py and match its exact capitalisation,
e.g. `from User import Trainee`, `from AccessController import AccessController`.

## Class design (as currently written)

### User.py
- `User(name, ID, level)`: public `name`, private card ID and level.
  - The card ID is NOT stored raw. `__init__` hashes it with `hashlib` (SHA256) and
    stores the hex digest (no salt yet).
  - `getCardId()` returns the stored hash. `getLevel()` returns the level.
  - `checkRawId(rawId)`: hashes a tapped raw ID and returns True if it matches the
    stored hash.
  - The base class has NO `AuthorizeAccess`; each subclass defines its own
    (polymorphism). Only the subclasses should be used.
- `Trainee(name, ID)`: level 1. `AuthorizeAccess(reqLevel)` always returns "Waiting"
  (a supervisor tap is needed), whatever the required level is.
- `CertifiedTechnician(name, ID)`: level 2. `AuthorizeAccess(reqLevel)` returns
  "Granted" if level >= reqLevel, else "Denied".
- `Admin(name, ID)`: level 3. `AuthorizeAccess(reqLevel)` always returns "Granted".

### Equipment.py
- `Equipment(name, reqLevel)`: public `name`, private required level, `getReqLevel()`.
- `Consumable(name, reqLevel, qty)`: adds public `quantity`.
  - `takeEquipment()`: lowers quantity by 1; raises `ValueError("Out of Stock")`
    if quantity is 0 or less.
  - `putEquipment()`: raises quantity by 1.
- `PowerTool(name, reqLevel)`: starts free (`occupied = False`, `holder = None`).
  - `Using(user)`: if the tool is already occupied, raises `ValueError("Already Occupied")`;
    otherwise sets `occupied = True` and `holder = user.getCardId()` (the hash).
    Returns None.
  - `Left()`: sets `occupied = False` and `holder = None`.
  - Equipment's required level is NOT checked inside these methods. The level check is
    done by the user's `AuthorizeAccess`, called from `AccessController.tap`.

### AccessPoint.py
- `AccessPoint(name, reqLevel)`: a door or machine, with public `name`, private
  required level and `getReqLevel()`.
- It is NOT a child of Equipment, because it is a place, not a tool.

### AccessController.py
- `AccessController()`: takes no arguments. Holds `UserList` and `LogList`, both created
  per object in `__init__`.
- `addUser(user)`: appends a user to `UserList`.
- `find(Id)`: loops through `UserList` and returns the first user whose
  `checkRawId(Id)` is True, or `None` if no one matches (a simple O(n) loop).
- `tap(rawId, accessPoint, supRawid=None)`: the access logic.
  - Finds the user with `find`. Unknown card -> "Denied".
  - Otherwise calls `user.AuthorizeAccess(accessPoint.getReqLevel())`.
  - If the result is "Waiting" (a Trainee) and a supervisor card was given, finds the
    supervisor: level >= 2 gives "Granted", unknown card or level 1 gives "Denied".
    With no supervisor card, the result stays "Waiting".
  - The supervisor is ignored for Technicians and Admins.
  - Every tap is logged as a dictionary appended to `LogList` with keys `"User"`
    (the user object, or `None` for an unknown card), `"AccessPoint"`, `"Time"`
    (`datetime.now()`) and `"Result"`. Returns the result string.
- Uses `datetime` from the standard library (flagged: may be outside the course).

## Build steps
1. User classes (DONE)
2. Equipment and AccessPoint classes (DONE)
3. Hash stored card IDs (DONE)
4. Access logic: tapped card -> find user -> AuthorizeAccess -> record result,
   plus the Trainee supervisor-tap rule (DONE)
5. Save users and logs to a file or database (NEXT)
6. GUI: user list, add/revoke, live log, simulated "Tap card" button
7. Real hardware (later)

## Status
Steps 1 to 4 are done and tested. Test taps against a level-2 AccessPoint gave the
expected results:
- Trainee alone: Waiting
- Trainee with Technician or Admin supervisor: Granted
- Trainee with unknown supervisor card: Denied
- Trainee with another Trainee as supervisor: Denied
- Technician with a Trainee as "supervisor": Granted (supervisor ignored)
- Six taps produced six log entries.

Still to test: second `Using` on a taken tool (should raise), `Left()` then reuse,
`putEquipment()`, and `takeEquipment()` on empty stock (should raise).
Not yet done: the level check for a supervisor against the AccessPoint's required level
(currently any level 2 or 3 supervisor is enough).
Next: step 5, saving users and logs.