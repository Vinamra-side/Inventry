# Saiko Timer for iPhone

Development build for iOS 16.2 or newer. Uses the existing hosted Saiko app inside WKWebView and an ActivityKit widget extension. No server changes or embedded credentials. The Safari Home Screen icon cannot start this Live Activity. Sign in separately inside Saiko Timer.

## Build on a Mac

Install Xcode and open it once. From this branch at the repository root run

```sh
brew install xcodegen
cd ios
xcodegen generate
xcodebuild -project Saiko.xcodeproj -scheme Saiko -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
open Saiko.xcodeproj
```

In Signing & Capabilities select your Apple team for both targets. If necessary replace SAIKO_ID in project.yml with a unique reverse domain ID and regenerate before selecting the team. Keep the widget identifier under that same prefix. Connect the iPhone, select it as the destination, enable Developer Mode if prompted and run the Saiko scheme.

## Device check

1. Allow Live Activities for Saiko Timer. Sign in as an operator. Opening a real roast already in progress for your account also works. Use a test deployment for test batches by changing the home URL in App/Saiko.swift before compiling. Starting and discarding batches on production changes actual stock.
2. Open Roasting with the correct location selected. Confirm the elapsed time against the batch, then lock the device. Verify the timer advances while locked. Check compact and expanded Dynamic Island on supported hardware. The minimal presentation uses an icon when iOS has limited space.
3. Return to Saiko Timer. Complete a test batch and verify the activity disappears. Repeat with discard on test data. Sign out and check that no activities remain.
4. Verify a second operator's batches do not create activities.

## Boundaries

This is a timer companion. Use Safari for workflows such as PDF downloads. It reads only the operator's active cards from the selected location in the authenticated web view. A Home Screen web notification preference is independent of iOS Live Activities. A change made elsewhere can leave a running timer until the app returns to the foreground with that location selected and successfully synchronizes. There is no background push service. The app depends on the current Saiko page markup. The native build, signing and device tests remain outstanding.
