import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';

export default class SideclickExtension extends Extension {
    enable() {
        this._stateFile = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_config_dir(), 'sideclick', 'focus-app'])
        );
        this._tracker = Shell.WindowTracker.get_default();
        this._lastAppId = null;
        this._focusWindowId = global.display.connect('notify::focus-window', () => this._writeFocus());
        this._focusAppId = this._tracker.connect('notify::focus-app', () => this._writeFocus());
        this._writeFocus();
    }

    _writeFocus() {
        const window = global.display.focus_window;
        let app = this._tracker ? this._tracker.focus_app : null;
        if (!app && window && this._tracker)
            app = this._tracker.get_window_app(window);

        let appId = '';
        if (app && !app.is_window_backed())
            appId = app.get_id() ?? '';
        else if (window)
            appId = window.get_gtk_application_id?.() ?? '';

        if (appId === this._lastAppId)
            return;
        this._lastAppId = appId;
        this._writeState(appId);
    }

    _writeState(appId) {
        if (!this._stateFile)
            return;
        try {
            this._stateFile.get_parent().make_directory_with_parents(null);
        } catch (_) {
            // The directory may already exist.
        }
        try {
            this._stateFile.replace_contents(
                new TextEncoder().encode(appId),
                null,
                false,
                Gio.FileCreateFlags.REPLACE_DESTINATION,
                null
            );
        } catch (error) {
            console.error(`Sideclick: could not update focused app: ${error}`);
        }
    }

    disable() {
        if (this._focusWindowId) {
            global.display.disconnect(this._focusWindowId);
            this._focusWindowId = null;
        }
        if (this._focusAppId && this._tracker) {
            this._tracker.disconnect(this._focusAppId);
            this._focusAppId = null;
        }
        this._writeState('');
        this._lastAppId = null;
        this._stateFile = null;
        this._tracker = null;
    }
}
