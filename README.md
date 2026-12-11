# TFT Meta Android prototype

This is a starter Android app for the TFT Meta Tracker concept. The app is an offline WebView wrapper around a mobile UI prototype.

## Included in this prototype
- Composition cards with illustrative tier labels
- Filters by tier, champion, and augment (combinable)
- Search
- Early-game and leveling guide panels
- Illustrative carry/tank item suggestions
- A placeholder board-positioning visualization

## Important limitations
- **This is not yet a live meta app.** The sample compositions, champion names, tiers, items, augments, and positions are illustrative placeholders, not current-set recommendations.
- Real automatic meta updates require a reliable, permitted data source/API and a backend or update service. That integration is not included yet.
- The board display is illustrative and must be replaced with verified hex coordinates/units for the active set.

## Build an APK
The included GitHub Actions workflow builds a debug APK and uploads it as an artifact.
1. Create a GitHub repository and upload these project files.
2. Push to the `main` branch, or open **Actions → Build Android APK → Run workflow**.
3. Open the completed workflow run and download the `TFT-Meta-debug-APK` artifact.
4. Unzip the artifact to get `app-debug.apk`, then install it on your Android phone. You may need to allow installation from that source.

Local build prerequisites: JDK 17, Android SDK platform 35/build tools 35.0.0, and Gradle 8.9.
