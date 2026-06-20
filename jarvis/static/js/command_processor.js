/* ==========================================================================
   MAX/JARVIS HYBRID CLIENT-SIDE COMMAND ENGINE & DIAGNOSTICS LOGGERS
   ========================================================================== */

// Global Performance Diagnostics Register
window.PerformanceDiagnostics = {
    sttLatency: 0,        // Speech recognition detection latency (ms)
    commandLatency: 0,    // Command processing execution delay (ms)
    apiRTT: 0,            // Backend request round-trip time (ms)
    fps: 60,              // Current animation rendering frame rate
    logs: []              // Sequential command logs
};

class ClientCommandEngine {
    constructor(uiController, audioEngine) {
        this.ui = uiController;
        this.audio = audioEngine;
        this.queue = [];
        this.isProcessingQueue = false;
        
        // Deduplication timer registry
        this.lastExecutedCommandStr = "";
        this.lastExecutedTimestamp = 0;
        
        this.pendingKillProcess = null;
        
        // Active local pattern configurations
        this.intentPatterns = [
            {
                name: 'open_settings',
                regex: /^(?:open settings|settings)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'settings' }, 'Opening...', 'SETTINGS', 'Opening Settings...')
            },
            {
                name: 'open_control_panel',
                regex: /^(?:open control panel|control panel)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'control panel' }, 'Opening...', 'CONTROL PANEL', 'Opening Control Panel...')
            },
            {
                name: 'open_task_manager',
                regex: /^(?:open task manager|task manager|open taskmgr|taskmgr)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'task manager' }, 'Opening...', 'TASK MANAGER', 'Opening Task Manager...')
            },
            {
                name: 'open_cmd',
                regex: /^(?:open command prompt|open cmd|command prompt|cmd)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'cmd' }, 'Opening...', 'CONSOLE', 'Opening Command Prompt...')
            },
            {
                name: 'open_powershell',
                regex: /^(?:open powershell|powershell)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'powershell' }, 'Opening...', 'CONSOLE', 'Opening PowerShell...')
            },
            {
                name: 'open_downloads',
                regex: /^(?:open downloads|downloads)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'downloads' }, 'Opened.', 'EXPLORER', 'Opening Downloads...')
            },
            {
                name: 'open_documents',
                regex: /^(?:open documents|documents)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'documents' }, 'Opened.', 'EXPLORER', 'Opening Documents...')
            },
            {
                name: 'open_desktop',
                regex: /^(?:open desktop|desktop)$/i,
                handler: () => this.executeOSAction('open_app', { app: 'desktop' }, 'Opened.', 'EXPLORER', 'Opening Desktop...')
            },
            {
                name: 'take_screenshot',
                regex: /^(?:take screenshot|screenshot|capture screen)$/i,
                handler: () => this.executeOSAction('screenshot', {}, 'Captured.', 'SCREENSHOT', 'Capturing screen...', 'os_screenshot')
            },
            {
                name: 'start_recording',
                regex: /^(?:start screen recording|start recording|record screen)$/i,
                handler: () => this.executeOSAction('start_record', {}, 'Done.', 'RECORD', 'Starting recording...')
            },
            {
                name: 'stop_recording',
                regex: /^(?:stop screen recording|stop recording|stop record)$/i,
                handler: () => this.executeOSAction('stop_record', {}, 'Done.', 'RECORD', 'Stopping recording...')
            },
            {
                name: 'ocr_screen',
                regex: /^(?:read screen text|read screen|ocr|screen scan|read text)$/i,
                handler: () => this.executeOSAction('ocr', {}, 'Done.', 'OCR SCAN', 'Scanning screen text...')
            },
            {
                name: 'list_windows',
                regex: /^(?:detect open windows|list windows|show windows|active windows)$/i,
                handler: () => this.executeOSAction('windows', {}, 'Done.', 'SYSTEM INFO', 'Listing open windows...')
            },
            {
                name: 'search_files',
                regex: /^(?:search file|search for file|search files for|search file for)\s+(.+)$/i,
                handler: (match) => this.executeOSAction('search_files', { query: match[1] }, 'Searching...', 'FILE SEARCH', `Searching for ${match[1]}...`)
            },
            {
                name: 'open_github',
                regex: /^(?:open github|github)$/i,
                handler: () => this.runOpenWebsite('github.com')
            },
            {
                name: 'open_gmail',
                regex: /^(?:open gmail|gmail)$/i,
                handler: () => this.runOpenWebsite('mail.google.com')
            },
            {
                name: 'open_linkedin',
                regex: /^(?:open linkedin|linkedin)$/i,
                handler: () => this.runOpenWebsite('linkedin.com')
            },
            {
                name: 'youtube_search',
                regex: /(?:play|search youtube for|youtube search for|youtube)\s+(.+)/i,
                handler: (match) => this.runYouTube(match[1])
            },
            {
                name: 'youtube_open',
                regex: /^(?:open youtube|youtube)$/i,
                handler: () => this.runYouTube()
            },
            {
                name: 'google_search',
                regex: /(?:search google for|google search for|search for|google)\s+(.+)/i,
                handler: (match) => this.runGoogle(match[1])
            },
            {
                name: 'google_open',
                regex: /^(?:open google|google)$/i,
                handler: () => this.runGoogle()
            },
            {
                name: 'open_website',
                regex: /(?:open website|open)\s+([a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}\S*)/i,
                handler: (match) => this.runOpenWebsite(match[1])
            },
            {
                name: 'calculate',
                regex: /(?:calculate|compute|solve)\s+(.+)/i,
                handler: (match) => this.runCalculate(match[1])
            },
            {
                name: 'get_weather',
                regex: /(?:weather in|weather for|check weather in|weather)\s+([a-zA-Z\s]+)/i,
                handler: (match) => this.runWeather(match[1])
            },
            {
                name: 'show_system_stats',
                regex: /^(?:system diagnostics|system stats|diagnostics|run system check|performance)$/i,
                handler: () => this.runDiagnostics()
            },
            {
                name: 'add_note',
                regex: /(?:create note|add note|write note|note)\s+(.+)/i,
                handler: (match) => this.runAddNote(match[1])
            },
            {
                name: 'add_reminder',
                regex: /(?:set reminder|remind me to|reminder)\s+(.+?)\s+in\s+(\d+)\s+(minute|second|hour)s?/i,
                handler: (match) => this.runAddReminder(match[1], match[2], match[3])
            },
            {
                name: 'whatsapp_open',
                regex: /^(?:open whatsapp|whatsapp)$/i,
                handler: () => this.runOpenAppOrFile('whatsapp')
            },
            {
                name: 'whatsapp_send',
                regex: /^(?:send whatsapp message to|send whatsapp to|whatsapp)\s+([a-zA-Z0-9]+)\s+(?:saying|message|text)?\s*(.+)$/i,
                handler: (match) => this.executeOSAction('whatsapp_send', { contact: match[1], message: match[2] }, 'Sending...', 'WHATSAPP', `Messaging ${match[1]}...`)
            },
            {
                name: 'type_text',
                regex: /^(?:type message|type text|type)\s+(.+)$/i,
                handler: (match) => this.executeOSAction('keyboard_type', { text: match[1] }, 'Typing...', 'KEYBOARD', 'Typing...')
            },
            {
                name: 'press_enter',
                regex: /^(?:press enter|enter)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['enter'] }, 'Done.', 'KEYBOARD', 'Enter key...')
            },
            {
                name: 'press_tab',
                regex: /^(?:press tab|tab)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['tab'] }, 'Done.', 'KEYBOARD', 'Tab key...')
            },
            {
                name: 'press_escape',
                regex: /^(?:press escape|escape|esc)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['esc'] }, 'Done.', 'KEYBOARD', 'Escape key...')
            },
            {
                name: 'select_all',
                regex: /^(?:select all)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['ctrl', 'a'] }, 'Done.', 'KEYBOARD', 'Select all...')
            },
            {
                name: 'copy',
                regex: /^(?:copy)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['ctrl', 'c'] }, 'Done.', 'KEYBOARD', 'Copying...')
            },
            {
                name: 'paste',
                regex: /^(?:paste)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['ctrl', 'v'] }, 'Done.', 'KEYBOARD', 'Pasting...')
            },
            {
                name: 'cut',
                regex: /^(?:cut)$/i,
                handler: () => this.executeOSAction('keyboard_hotkey', { keys: ['ctrl', 'x'] }, 'Done.', 'KEYBOARD', 'Cutting...')
            },
            {
                name: 'open_recent_file',
                regex: /^(?:open recent file|open recent|recent file)$/i,
                handler: () => this.executeOSAction('open_recent_file', {}, 'Opened.', 'SYSTEM', 'Opening recent file...')
            },
            {
                name: 'open_latest_screenshot',
                regex: /^(?:open latest screenshot|open last screenshot|open screenshot|latest screenshot)$/i,
                handler: () => this.executeOSAction('open_latest_screenshot', {}, 'Opened.', 'SYSTEM', 'Opening latest screenshot...')
            },
            {
                name: 'open_last_download',
                regex: /^(?:open last download|open latest download|last download|latest download)$/i,
                handler: () => this.executeOSAction('open_last_download', {}, 'Opened.', 'SYSTEM', 'Opening last download...')
            },
            {
                name: 'kill_process',
                regex: /^(?:kill|terminate|stop|close)\s+(.+)$/i,
                handler: (match) => this.promptKillProcess(match[1])
            },
            {
                name: 'open_app_or_file',
                regex: /^(?:open|launch|run)\s+(.+)$/i,
                handler: (match) => this.runOpenAppOrFile(match[1])
            }
        ];
    }

    logDiagnostic(actionName, status, duration, details = "") {
        const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        const logEntry = `[${timeStr}] ACTION: ${actionName.toUpperCase()} // STATUS: ${status.toUpperCase()} // ${duration}ms // ${details}`;
        
        window.PerformanceDiagnostics.logs.unshift(logEntry);
        if (window.PerformanceDiagnostics.logs.length > 50) {
            window.PerformanceDiagnostics.logs.pop();
        }
        
        console.log(`[MAX ENGINE] ${logEntry}`);
        
        // Push update directly to the UI logs if open
        if (this.ui && typeof this.ui.renderDiagnosticsLogs === 'function') {
            this.ui.renderDiagnosticsLogs();
        }
    }

    /**
     * Parse input message against local intents to see if we can execute instantly!
     */
    async matchAndExecuteLocalIntent(text) {
        let query = text.trim();
        if (!query) return false;

        // Clean up common persona suffix and prefix address words to avoid matching them as search terms
        // e.g. "open youtube bro" -> "open youtube"
        const addressWords = ['bro', 'buddy', 'anna', 'mama', 'orey', 'boss', 'arun', 'tammudu', 'bhai', 'bhaiya', 'machara', 'champion', 'star', 'player', 'carry', 'student'];
        let words = query.split(/\s+/);
        if (words.length > 1) {
            // Check last word (remove common punctuation suffixes first)
            let lastWord = words[words.length - 1].toLowerCase().replace(/[!.,?]+$/, '');
            if (addressWords.includes(lastWord)) {
                words.pop();
                query = words.join(' ');
            }
            // Check first word
            if (words.length > 1) {
                let firstWord = words[0].toLowerCase().replace(/[!.,?]+$/, '');
                if (addressWords.includes(firstWord)) {
                    words.shift();
                    query = words.join(' ');
                }
            }
        }

        // Deduplication safety check: prevent double triggers inside 1.5 seconds
        const now = Date.now();
        if (query === this.lastExecutedCommandStr && (now - this.lastExecutedTimestamp) < 1500) {
            console.warn("[MAX ENGINE] Duplicate execution blocked for command:", query);
            return true;
        }

        for (const pattern of this.intentPatterns) {
            const match = query.match(pattern.regex);
            if (match) {
                this.lastExecutedCommandStr = query;
                this.lastExecutedTimestamp = now;
                
                // Enqueue command for thread-safe sequential execution
                this.enqueueCommand(pattern.name, () => pattern.handler(match));
                return true;
            }
        }
        return false;
    }

    /**
     * Enqueue command for sequential execution
     */
    enqueueCommand(name, handler) {
        this.queue.push({ name, handler });
        this.processQueue();
    }

    async processQueue() {
        if (this.isProcessingQueue || this.queue.length === 0) return;
        
        this.isProcessingQueue = true;
        const task = this.queue.shift();
        const start = performance.now();
        
        try {
            this.logDiagnostic(task.name, 'queued', 0, "Initiating core sector...");
            
            // Clean active synthesis before running command to clear buffers
            if (this.audio) this.audio.stopSpeaking();
            
            // Play quick oscillator wake chirp to confirm receipt
            if (this.audio) this.audio._synthesizeSound('wake');
            
            // Update UI orb and status instantly
            if (this.ui) {
                this.ui.setSystemState('PROCESSING');
            }

            const result = await task.handler();
            const end = performance.now();
            const duration = Math.round(end - start);
            
            window.PerformanceDiagnostics.commandLatency = duration;
            
            if (result) {
                this.logDiagnostic(task.name, 'success', duration, "Action completed.");
                if (this.audio) this.audio._synthesizeSound('success');
            } else {
                this.logDiagnostic(task.name, 'failed', duration, "Action execution returned false.");
                if (this.audio) this.audio._synthesizeSound('error');
            }
        } catch (err) {
            const duration = Math.round(performance.now() - start);
            this.logDiagnostic(task.name, 'faulted', duration, err.toString());
            if (this.audio) this.audio._synthesizeSound('error');
        } finally {
            this.isProcessingQueue = false;
            // Scan for subsequent tasks
            setTimeout(() => this.processQueue(), 50);
        }
    }

    /**
     * Window opener with host-side secondary fallback routing
     */
    async safeLaunchLink(url, actionName) {
        console.log(`[MAX ENGINE] Attempting browser window.open portal: ${url}`);
        let newWin = null;
        try {
            newWin = window.open(url, '_blank');
        } catch (e) {
            console.warn("Client popups blocked or failed:", e);
        }

        if (!newWin || newWin.closed || typeof newWin.closed === 'undefined') {
            console.warn("[MAX ENGINE] Client launch blocked. Routing host secondary fallback...");
            if (this.ui) {
                this.ui.showToast('POPUP BLOCKED', 'Rerouting launch directly to host server grid...', 'warning');
            }
            
            // FALLBACK: Dispatch control command to host OS server directly so it opens!
            try {
                const res = await MaxAPI.triggerOSControl('open_app', { app: url });
                if (res.status === 'success') {
                    this.logDiagnostic(actionName, 'host_fallback_ok', 0, "Opened via OS server module.");
                    return true;
                }
            } catch (err) {
                console.error("OS server-side launch fallback also failed:", err);
            }
            return false;
        }
        return true;
    }

    // ==========================================
    // SECTOR DIRECTIVE LOGICAL HANDLERS
    // ==========================================
    
    async runYouTube(query = "") {
        const speakText = query ? "Searching..." : "Opening...";
        const url = query ? `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}` : "https://youtube.com";
        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText, { action: 'youtube_search', query: query || 'YouTube Home' });
        }
        return this.safeLaunchLink(url, 'youtube_open');
    }

    async runGoogle(query = "") {
        const speakText = query ? "Searching..." : "Opening...";
        const url = query ? `https://www.google.com/search?q=${encodeURIComponent(query)}` : "https://google.com";
        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText, { action: 'google_search', query: query || 'Google Home' });
        }
        return this.safeLaunchLink(url, 'google_open');
    }

    async runOpenWebsite(domain) {
        let url = domain.trim();
        if (!url.startsWith('http://') && !url.startsWith('https://')) {
            url = 'https://' + url;
        }
        const speakText = "Opening...";
        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText, { action: 'open_website', url: url });
        }
        return this.safeLaunchLink(url, 'open_website');
    }

    async runCalculate(expression) {
        const cleanExpression = expression.replace(/[^0-9+\-*/().\s]/g, '');
        try {
            const mathVal = Function(`"use strict"; return (${cleanExpression})`)();
            const speakText = "Done.";
            if (this.audio) this.audio.speak(speakText);
            if (this.ui) {
                this.ui.addChatMessage('model', `${speakText}\nResult: ${mathVal}`, { action: 'calculate', expression: expression });
            }
            return true;
        } catch (e) {
            console.error("Math eval error:", e);
            if (this.ui) this.ui.addChatMessage('model', `Failed to calculate: "${expression}"`);
            return false;
        }
    }

    async runWeather(location) {
        const speakText = "Searching...";
        if (this.audio) this.audio.speak(speakText);
        try {
            const res = await MaxAPI.getWeather(location);
            if (res.status === 'success' && this.ui) {
                this.ui.updateWeatherUI(res.data);
                this.ui.addChatMessage('model', `${speakText}\nWeather in ${location}: ${Math.round(res.data.temp)}°C, ${res.data.condition}`, { action: 'get_weather', location: location });
                return true;
            }
        } catch (err) {
            console.error("Local weather fetch failed:", err);
        }
        return false;
    }

    async runDiagnostics() {
        const speakText = "Done.";
        if (this.audio) this.audio.speak(speakText);
        try {
            const res = await MaxAPI.getSystemStatus();
            if (res.status === 'success' && this.ui) {
                this.ui.updateServerTelemetry(res.data);
                this.ui.addChatMessage('model', speakText, { action: 'show_system_stats' });
                return true;
            }
        } catch (err) {
            console.error("Local system stats fail:", err);
        }
        return false;
    }

    async runAddNote(content) {
        const title = "QUICK MEMO";
        const speakText = "Done.";
        if (this.audio) this.audio.speak(speakText);
        try {
            const res = await MaxAPI.addNote(title, content);
            if (res.status === 'success') {
                if (this.ui) {
                    const notesRes = await MaxAPI.getNotes();
                    this.ui.renderNotesList(notesRes.data, async (noteId) => {
                        await MaxAPI.deleteNote(noteId);
                        const n = await MaxAPI.getNotes();
                        this.ui.renderNotesList(n.data, () => {});
                    });
                    this.ui.addChatMessage('model', speakText, { action: 'add_note', title: title, content: content });
                }
                return true;
            }
        } catch (err) {
            console.error("Write memo failed:", err);
        }
        return false;
    }

    async runAddReminder(text, timeAmount, timeUnit) {
        const speakText = "Done.";
        if (this.audio) this.audio.speak(speakText);
        
        try {
            const now = new Date();
            const amount = parseInt(timeAmount);
            if (timeUnit.startsWith('second')) now.setSeconds(now.getSeconds() + amount);
            else if (timeUnit.startsWith('minute')) now.setMinutes(now.getMinutes() + amount);
            else if (timeUnit.startsWith('hour')) now.setHours(now.getHours() + amount);
            
            // Format YYYY-MM-DD HH:MM:SS
            const formattedTime = now.getFullYear() + '-' +
                String(now.getMonth() + 1).padStart(2, '0') + '-' +
                String(now.getDate()).padStart(2, '0') + ' ' +
                String(now.getHours()).padStart(2, '0') + ':' +
                String(now.getMinutes()).padStart(2, '0') + ':' +
                String(now.getSeconds()).padStart(2, '0');
                
            const res = await MaxAPI.addReminder(text, formattedTime);
            if (res.status === 'success') {
                if (this.ui) {
                    const rems = await MaxAPI.getReminders();
                    this.ui.renderRemindersMarquee(rems.data, async (remId) => {
                        await MaxAPI.deleteReminder(remId);
                        const r = await MaxAPI.getReminders();
                        this.ui.renderRemindersMarquee(r.data, () => {});
                    });
                    this.ui.addChatMessage('model', speakText, { action: 'add_reminder', text: text, time: formattedTime });
                }
                return true;
            }
        } catch (err) {
            console.error("Add reminder failed:", err);
        }
        return false;
    }

    promptKillProcess(processName) {
        this.pendingKillProcess = processName;
        const speakText = `Kill ${processName}?`;
        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText);
            this.ui.showToast('CONFIRMATION', speakText);
        }
        return true;
    }

    async executeOSAction(action, params, speakText, toastTitle, toastDesc, cmdBlockAction = null) {
        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText, cmdBlockAction ? { action: cmdBlockAction, ...params } : null);
            this.ui.showToast(toastTitle, toastDesc);
        }
        try {
            let res;
            if (action === 'start_record') {
                res = await MaxAPI.startScreenRecording();
            } else if (action === 'stop_record') {
                res = await MaxAPI.stopScreenRecording();
                if (res.status === 'success') {
                    this.ui.addChatMessage('model', `Screen recording saved to: <br><a href="${res.data.url}" target="_blank" style="color: var(--color-cyan); text-decoration: underline;">${res.data.filename}</a>`);
                }
            } else if (action === 'ocr') {
                res = await MaxAPI.runScreenOCR();
                if (res.status === 'success') {
                    this.ui.addChatMessage('model', `OCR Screen Scan Result:\n\`\`\`\n${res.text || 'No text detected on screen.'}\n\`\`\``);
                }
            } else if (action === 'windows') {
                res = await MaxAPI.getActiveWindows();
                if (res.status === 'success') {
                    const list = res.windows.map(w => `- ${w}`).join('\n');
                    this.ui.addChatMessage('model', `Active Window Titles:\n${list || 'No active windows found.'}`);
                }
            } else {
                res = await MaxAPI.triggerOSControl(action, params);
                if (res.status === 'success' && action === 'search_files') {
                    const files = res.results.map(f => `- [${f.folder}] ${f.name} (at ${f.path})`).join('\n');
                    this.ui.addChatMessage('model', `File Search Results:\n${files || 'No files found.'}`);
                }
            }
            return res.status === 'success';
        } catch (err) {
            console.error(`Failed to execute OS action ${action}:`, err);
            return false;
        }
    }

    async runOpenAppOrFile(target) {
        const cleanTarget = target.trim();
        const speakText = "Opening...";

        if (this.audio) this.audio.speak(speakText);
        if (this.ui) {
            this.ui.addChatMessage('model', speakText, { action: 'os_open_app', app: cleanTarget });
            this.ui.showToast('LAUNCHING', `Opening ${cleanTarget}...`);
        }

        try {
            const res = await MaxAPI.triggerOSControl('open_app', { app: cleanTarget });
            return res.status === 'success';
        } catch (err) {
            console.error("Failed to open app/file:", err);
            return false;
        }
    }
}
