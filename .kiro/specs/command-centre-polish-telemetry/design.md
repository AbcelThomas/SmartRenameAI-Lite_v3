# Command Centre Polish & Telemetry Bugfix Design

## Overview

This design addresses four non-critical but user-impacting issues in the SmartRenameAI Lite v3 Command Centre: (1) PyQt6 font warning noise on Windows, (2) placeholder GPU telemetry instead of real metrics, (3) missing OCR/Tesseract validation, and (4) minimal Ollama offline guidance. The fixes introduce a new `utils/system_info.py` module for centralized telemetry, a `GPUMonitorThread` worker for real-time GPU data, validation hooks in settings dialog, and enhanced error messaging with actionable guidance. All changes preserve existing functionality and maintain the passing test suite.

## Glossary

- **Bug_Condition_1 (C1)**: Application launches on Windows AND PyQt6 emits "QFontDatabase: Cannot find font directory" to stderr
- **Bug_Condition_2 (C2)**: Panel B GPU metrics display AND system has NVIDIA GPU with pynvml available BUT shows "—%" placeholder
- **Bug_Condition_3 (C3)**: User enables OCR checkbox in settings AND Tesseract is not installed on PATH
- **Bug_Condition_4 (C4)**: Ollama service is unreachable during connection probe OR ollama command not found on system
- **Property (P)**: The desired behavior after fixes are applied for each bug condition
- **Preservation**: All existing tests pass, core renaming functionality unaffected, existing telemetry (CPU/RAM) continues working
- **pynvml**: NVIDIA GPU management library (Python bindings for NVML) used to query GPU utilization
- **Tesseract OCR**: Open-source OCR engine required for image text extraction feature
- **MiniSparkline**: Widget in Panel B that renders historical telemetry data as a small line chart
- **StatusLED**: Visual indicator widget showing online/offline/warning states
- **WorkerThread**: PyQt6 QThread subclass for background telemetry polling

## Bug Details

### Bug Condition 1: Font Warning Noise

The PyQt6 font subsystem emits a warning to stderr on Windows when the font database directory structure is non-standard or not found during initialization. This occurs on every launch and creates noise in log files.

**Formal Specification:**
```
FUNCTION isBugCondition1(context)
  INPUT: context of type ApplicationStartup
  OUTPUT: boolean
  
  RETURN context.platform == 'Windows'
         AND context.qtVersion.startsWith('PyQt6')
         AND stderrContains("QFontDatabase: Cannot find font directory")
END FUNCTION
```

**Examples:**
- **Windows 11 + PyQt6**: Application launches, stderr shows font warning before main window appears
- **Windows 10 + PyQt6**: Same warning appears in console or log capture
- **Linux/macOS**: No warning (platform-specific issue)

### Bug Condition 2: GPU Telemetry Placeholder

Panel B AI Core Monitor displays "—%" for GPU usage even when an NVIDIA GPU is present. The `update_gpu()` method is never called because no telemetry worker exists to query GPU hardware.

**Formal Specification:**
```
FUNCTION isBugCondition2(context)
  INPUT: context of type TelemetryContext
  OUTPUT: boolean
  
  RETURN context.panelB.gpu_kv.text == "—%"
         AND context.panelB.gpu_spark.dataPoints.isEmpty()
         AND systemHasNvidiaGPU()
         AND pynvmlIsAvailable()
END FUNCTION
```

**Examples:**
- **System with RTX 3060**: Panel B shows "—%" despite GPU being active during inference
- **System with GTX 1080**: Sparkline remains flat with no data points
- **System without GPU**: Correctly shows "—%" (expected behavior, not a bug)
- **System with AMD GPU**: Shows "—%" because pynvml only supports NVIDIA (expected)

### Bug Condition 3: OCR Validation Missing

The settings dialog allows users to enable OCR without checking if Tesseract is installed. This can cause silent failures or crashes during analysis when image files are processed with OCR enabled.

**Formal Specification:**
```
FUNCTION isBugCondition3(context)
  INPUT: context of type SettingsChange
  OUTPUT: boolean
  
  RETURN context.ocrCheckbox.isChecked() == true
         AND NOT tesseractCommandExists()
         AND context.showedWarning == false
END FUNCTION
```

**Examples:**
- **User enables OCR toggle**: Settings save successfully, no immediate feedback
- **Analysis runs with OCR enabled**: Image files are skipped or analysis crashes with unclear error
- **User with Tesseract installed**: No issue (expected behavior)

### Bug Condition 4: Ollama Offline Guidance Minimal

When Ollama is unreachable, Panel A shows "OFFLINE" status but provides no guidance on how to start the service or install it if missing. Users must manually check logs or documentation.

**Formal Specification:**
```
FUNCTION isBugCondition4(context)
  INPUT: context of type OllamaProbe
  OUTPUT: boolean
  
  RETURN context.probeResult == ConnectionFailed
         AND (context.error == Timeout OR context.error == CommandNotFound)
         AND context.tooltipText == "OFFLINE"
         AND context.actionableGuidance == null
END FUNCTION
```

**Examples:**
- **Ollama installed but not running**: Status shows "OFFLINE", no hint to run `ollama serve`
- **Ollama not installed**: Status shows "OFFLINE", no link to installation docs
- **User changes host in settings**: Must manually restart app to retry connection

## Expected Behavior

### Bug Fix 1: Font Warning Suppression

**Goal**: Suppress PyQt6 font warnings on Windows without affecting font rendering or other Qt subsystems.

**Implementation**: Install a custom message handler using `qInstallMessageHandler()` that filters out the specific "QFontDatabase: Cannot find font directory" warning pattern before stderr output.

**Preservation**: All other Qt warnings and errors must still be emitted to stderr.

### Bug Fix 2: GPU Telemetry Integration

**Goal**: Display real NVIDIA GPU utilization in Panel B when available, fall back to "N/A" gracefully when unavailable.

**Implementation**: 
1. Create `utils/system_info.py` module with `get_gpu_usage()` function that uses pynvml
2. Add `GPUMonitorThread` worker in `gui/command_centre/workers.py` that polls GPU every 1 second
3. Connect worker signals to `panel_b.update_gpu()` method
4. Handle ImportError for missing pynvml and fallback to None return value

**Preservation**: Existing CPU/RAM telemetry continues working. Panel B layout unchanged. MiniSparkline animation behavior unchanged.

### Bug Fix 3: OCR Validation and Guidance

**Goal**: Validate Tesseract availability when OCR is enabled and show warning with installation link if missing.

**Implementation**:
1. Add `check_tesseract_available()` function in `utils/system_info.py` that checks PATH for tesseract command
2. In `SettingsDialog._save()`, call validation after OCR checkbox state changes
3. Show QMessageBox with warning and installation link if Tesseract not found
4. In analysis engines, wrap OCR calls with try/except and log clear error message on failure

**Preservation**: OCR toggle functionality unchanged. Settings persistence unchanged. Analysis continues without OCR when unavailable.

### Bug Fix 4: Enhanced Ollama Offline UX

**Goal**: Provide actionable guidance when Ollama is offline or not installed, including tooltips, test button, and auto-retry on settings changes.

**Implementation**:
1. Add tooltip to `_StatusRow` widget in `panel_a.py` with dynamic content based on error type
2. Add "Test Connection" button in `SettingsDialog` next to Ollama host field
3. Enhance `ollama_client.py` error messages to distinguish between connection timeout and command not found
4. Add auto-retry logic in settings dialog when host changes are saved
5. Include installation link in tooltip/logs: `https://ollama.com/download`

**Preservation**: Existing Ollama status display unchanged. Model dropdown behavior unchanged. Connection timeout values unchanged.

## Hypothesized Root Cause

### Font Warning (Bug 1)

**Root Cause**: PyQt6 on Windows attempts to enumerate font directories using hard-coded paths that may not exist on all systems. The warning is benign but noisy.

**Evidence**: Qt source code shows font database initialization logs warnings when directories are missing, but continues with fallback behavior.

### GPU Placeholder (Bug 2)

**Root Cause**: No background worker thread polls GPU metrics. The `update_gpu()` method exists in Panel B but is never called because no telemetry pipeline feeds it data.

**Evidence**: Code review shows CPU telemetry has polling logic in main window, but GPU telemetry is stubbed out with placeholder "—%".

### OCR Validation Missing (Bug 3)

**Root Cause**: Settings dialog saves OCR toggle state without validation. The assumption was users would only enable it if Tesseract is installed, but no enforcement exists.

**Evidence**: `SettingsDialog._save()` method directly persists checkbox state without calling any validation functions.

### Ollama Guidance Minimal (Bug 4)

**Root Cause**: Ollama connection probe returns binary online/offline state without error details. UI only displays status LED and label without tooltips or action buttons.

**Evidence**: `panel_a.py` `_StatusRow` widget has no tooltip property. `ollama_client.py` returns `None` on any exception without distinguishing error types.

## Correctness Properties

Property 1: Bug Condition 1 - Font Warning Suppression

_For any_ application launch on Windows where PyQt6 would emit font directory warnings, the fixed code SHALL filter out "QFontDatabase: Cannot find font directory" messages from stderr output while preserving all other Qt warnings and errors.

**Validates: Requirements 2.1**

Property 2: Bug Condition 2 - Real GPU Telemetry

_For any_ system with an NVIDIA GPU and pynvml available, the fixed Panel B SHALL display actual GPU utilization percentage updated every 1 second, and the MiniSparkline SHALL render GPU usage history with data points ranging from 0.0 to 1.0.

**Validates: Requirements 2.2, 2.3**

Property 3: Bug Condition 2 - Graceful GPU Fallback

_For any_ system without pynvml or without an NVIDIA GPU, the fixed Panel B SHALL display "N/A" in the GPU usage field and an empty sparkline without throwing exceptions or logging errors.

**Validates: Requirements 2.4**

Property 4: Bug Condition 3 - OCR Tesseract Validation

_For any_ settings dialog OCR checkbox state change where Tesseract is not found on PATH, the fixed dialog SHALL display a QMessageBox warning containing the text "Tesseract not found" and the installation URL "https://github.com/tesseract-ocr/tesseract".

**Validates: Requirements 2.5, 2.6**

Property 5: Bug Condition 3 - OCR Graceful Degradation

_For any_ analysis operation with OCR enabled where Tesseract execution fails, the fixed code SHALL log a clear error message and continue analysis without OCR, returning results for non-image files or non-OCR features.

**Validates: Requirements 2.7**

Property 6: Bug Condition 4 - Ollama Offline Tooltips

_For any_ Ollama connection probe failure where the service is not reachable, the fixed Panel A status row SHALL display a tooltip containing either "Start with: ollama serve" (if command exists) or "Install from: https://ollama.com/download" (if command not found).

**Validates: Requirements 2.8, 2.9**

Property 7: Bug Condition 4 - Settings Dialog Test Connection

_For any_ Ollama host setting change in the settings dialog, the fixed dialog SHALL provide a "Test Connection" button that probes connectivity on demand and SHALL auto-retry connection after saving changes without requiring application restart.

**Validates: Requirements 2.10, 2.11**

Property 8: Preservation - Core Functionality

_For any_ file scanning, analysis, or renaming operation, the fixed code SHALL produce identical results to the original code when telemetry features (GPU, OCR, Ollama status) are unavailable or disabled.

**Validates: Requirements 3.2, 3.8, 3.9**

Property 9: Preservation - Test Suite Integrity

_For any_ execution of the existing test suite (84 tests), the fixed codebase SHALL pass all tests without modification to test expectations or test code (except for new tests covering new features).

**Validates: Requirements 3.1, 3.10**

## Fix Implementation

### Changes Required

#### 1. Create `utils/system_info.py` Module

**File**: `utils/system_info.py` (new file)

**Purpose**: Centralized telemetry and system validation functions

**Functions**:

```python
def get_gpu_usage() -> float | None:
    """
    Returns current NVIDIA GPU utilization as percentage (0.0-100.0).
    Returns None if pynvml unavailable or no NVIDIA GPU found.
    Uses pynvml.nvmlDeviceGetUtilizationRates() for primary GPU.
    """

def check_tesseract_available() -> bool:
    """
    Returns True if tesseract command is available on PATH.
    Uses shutil.which('tesseract') for cross-platform check.
    """

def get_ollama_status() -> dict[str, Any]:
    """
    Enhanced Ollama probe that returns:
    {
        'online': bool,
        'error_type': 'timeout' | 'command_not_found' | None,
        'guidance': str (actionable message)
    }
    Uses subprocess to check if 'ollama' command exists.
    """

def suppress_qt_font_warnings() -> None:
    """
    Installs Qt message handler on Windows to filter font warnings.
    Calls qInstallMessageHandler with custom filter function.
    Only active on win32 platform.
    """
```

**Dependencies**:
- `pynvml` (optional) - try/except ImportError
- `shutil.which` for command detection
- `subprocess` for ollama command check
- `sys.platform` for Windows detection
- `PyQt6.QtCore.qInstallMessageHandler` for warning suppression

#### 2. Modify `app/desktop_main.py`

**File**: `app/desktop_main.py`

**Changes**:
1. Import `suppress_qt_font_warnings` from `utils.system_info`
2. Call `suppress_qt_font_warnings()` before QApplication instantiation
3. Only call on Windows (check `sys.platform == 'win32'`)

**Code Location**: Near line 10-20, before app = QApplication(sys.argv)

#### 3. Create `GPUMonitorThread` Worker

**File**: `gui/command_centre/workers.py`

**New Class**: `GPUMonitorThread(QThread)`

**Behavior**:
- Inherits from QThread
- Emits signal `gpu_updated(float)` with percentage value
- Polls `get_gpu_usage()` every 1000ms in run() loop
- If `get_gpu_usage()` returns None, emits -1.0 to signal "N/A" state
- Includes `stop()` method to cleanly terminate polling loop

**Signals**:
```python
gpu_updated = pyqtSignal(float)  # -1.0 means N/A, otherwise 0.0-100.0
```

**Integration Point**: Instantiated in `main_window.py` alongside existing workers

#### 4. Modify `gui/command_centre/panel_b.py`

**File**: `gui/command_centre/panel_b.py`

**Changes**:
1. Update `update_gpu()` method signature to handle None/N/A case:
   ```python
   def update_gpu(self, pct: float) -> None:
       if pct < 0:
           self._gpu_kv.set_value("N/A")
           # Don't push to sparkline
       else:
           self._gpu_kv.set_value(f"{pct:.0f}%")
           self._gpu_spark.push(pct / 100.0)
   ```

**No Structural Changes**: Layout and widget hierarchy unchanged

#### 5. Modify `gui/command_centre/main_window.py`

**File**: `gui/command_centre/main_window.py`

**Changes**:
1. Import `GPUMonitorThread` from `.workers`
2. Instantiate `self._gpu_worker = GPUMonitorThread()` in `__init__`
3. Connect signal: `self._gpu_worker.gpu_updated.connect(self._panel_b.update_gpu)`
4. Start worker: `self._gpu_worker.start()`
5. Stop worker in `closeEvent()`: `self._gpu_worker.stop(); self._gpu_worker.wait()`

**Code Location**: After existing CPU/RAM telemetry setup

#### 6. Modify `gui/command_centre/settings_dialog.py`

**File**: `gui/command_centre/settings_dialog.py`

**Changes**:

**A. Import validation function**:
```python
from utils.system_info import check_tesseract_available, get_ollama_status
```

**B. Add "Test Connection" button for Ollama**:
- In `_build_ui()`, add QPushButton next to `_host_edit` field
- Connect to new method `_test_ollama_connection()`
- Display QMessageBox with connection result (online/offline + guidance)

**C. Add OCR validation in `_save()` method**:
```python
if self._ocr_chk.isChecked() and not check_tesseract_available():
    QMessageBox.warning(
        self,
        "Tesseract Not Found",
        "Tesseract is not installed or not on PATH.\n\n"
        "Install from: https://github.com/tesseract-ocr/tesseract"
    )
    # Still save setting - user may install later
```

**D. Add auto-retry for Ollama host changes**:
```python
# In _save(), after updating ollama_host
if self._host_edit.text() != current["ollama_host"]:
    # Trigger reconnection attempt
    # Emit signal to main window to re-probe Ollama
```

**Code Location**: Methods scattered through class, primarily in `_build_ui()` and `_save()`

#### 7. Modify `gui/command_centre/panel_a.py`

**File**: `gui/command_centre/panel_a.py`

**Changes**:

**A. Enhance `_StatusRow` class**:
```python
def set_tooltip(self, tooltip: str) -> None:
    """Set tooltip text for status value label."""
    self._value_lbl.setToolTip(tooltip)
```

**B. Update `update_ollama()` method in `SystemOverviewPanel`**:
```python
def update_ollama(self, online: bool, tooltip: str = "", model: str = "—") -> None:
    self._ollama_status.set_status(
        "online" if online else "offline",
        "ONLINE" if online else "OFFLINE",
    )
    if tooltip:
        self._ollama_status.set_tooltip(tooltip)
    self._model_label.setText(model)
```

**Code Location**: Within `_StatusRow` and `SystemOverviewPanel` classes

#### 8. Enhance `engines/ollama_client.py`

**File**: `engines/ollama_client.py`

**Changes**:

**A. Update `list_installed()` to return error details**:
```python
def list_installed(timeout: float = 1.5) -> tuple[set[str] | None, str | None]:
    """
    Returns (set of model names, error_message).
    Error messages include actionable guidance:
    - "Connection timeout. Start with: ollama serve"
    - "Command not found. Install from: https://ollama.com/download"
    """
```

**B. Add helper function**:
```python
def check_ollama_command_exists() -> bool:
    """Returns True if 'ollama' command is on PATH."""
    return shutil.which('ollama') is not None
```

**Code Location**: Module-level functions

#### 9. Modify Analysis Engines for OCR Error Handling

**File**: `engines/text_engine.py` or `engines/image_engine.py` (whichever calls Tesseract)

**Changes**:
```python
try:
    # Existing OCR code
    text = pytesseract.image_to_string(image)
except Exception as e:
    logger.error(f"OCR failed (Tesseract may not be installed): {e}")
    logger.info("Install Tesseract from: https://github.com/tesseract-ocr/tesseract")
    # Return empty text or skip OCR gracefully
    text = ""
```

**Code Location**: Wherever `pytesseract` is called (likely in image analysis flow)

#### 10. Update Test Fixtures

**File**: `tests/test_telemetry.py` (new file)

**Purpose**: Mock GPU and OCR checks to avoid hardware dependencies in CI

**Test Cases**:
- `test_gpu_usage_with_pynvml_unavailable()` - mock ImportError, verify None returned
- `test_gpu_usage_with_no_gpu()` - mock pynvml exception, verify None returned
- `test_tesseract_check_found()` - mock shutil.which returning path, verify True
- `test_tesseract_check_not_found()` - mock shutil.which returning None, verify False
- `test_ollama_status_offline()` - mock connection timeout, verify error_type
- `test_ollama_status_command_not_found()` - mock subprocess CommandNotFound

**Mocking Strategy**: Use `unittest.mock.patch` for `pynvml`, `shutil.which`, `subprocess`

## Testing Strategy

### Validation Approach

The testing strategy follows a three-phase approach: (1) exploratory testing on unfixed code to confirm root causes, (2) unit testing with mocks to isolate telemetry functions from hardware, and (3) integration testing on fixed code to verify end-to-end behavior. All new features degrade gracefully when dependencies are missing (pynvml, tesseract, ollama), ensuring the core renaming functionality remains intact.

### Exploratory Bug Condition Checking

**Goal**: Surface counterexamples that demonstrate bugs BEFORE implementing fixes. Confirm root cause hypotheses.

**Test Plan**:

**Bug 1 - Font Warning**:
1. Launch app on Windows with stderr redirected to file
2. Search file for "QFontDatabase" string
3. Expected: Warning present in unfixed code

**Bug 2 - GPU Placeholder**:
1. Launch app with NVIDIA GPU and pynvml installed
2. Observe Panel B GPU usage field after 5 seconds
3. Expected: Shows "—%" in unfixed code despite GPU being active

**Bug 3 - OCR Missing Validation**:
1. Uninstall Tesseract or remove from PATH
2. Enable OCR checkbox in settings dialog
3. Click Save
4. Expected: No warning shown, settings saved successfully in unfixed code

**Bug 4 - Ollama Offline Minimal Guidance**:
1. Stop Ollama service (`killall ollama` or close process)
2. Launch app and observe Panel A Ollama status
3. Hover over status label
4. Expected: No tooltip, no actionable guidance in unfixed code

**Expected Counterexamples**:
- Font warnings clutter stderr on Windows launches
- GPU metrics remain at placeholder despite working hardware
- OCR toggle saves without validation, later causes silent failures
- Ollama offline status provides no hints for resolution

### Fix Checking

**Goal**: Verify that for all inputs where bug conditions hold, fixed functions produce expected behavior.

#### Unit Tests for utils/system_info.py

**Test: Font Warning Suppression**
```
GIVEN Windows platform
WHEN suppress_qt_font_warnings() is called before QApplication init
THEN Qt message handler is installed
AND "QFontDatabase: Cannot find font directory" messages are filtered
AND other Qt warnings pass through unchanged
```

**Test: GPU Usage - Available**
```
GIVEN pynvml imported successfully
AND NVIDIA GPU device detected
WHEN get_gpu_usage() is called
THEN return value is float between 0.0 and 100.0
```

**Test: GPU Usage - Unavailable**
```
GIVEN pynvml ImportError OR no NVIDIA GPU
WHEN get_gpu_usage() is called
THEN return value is None
AND no exceptions are raised
```

**Test: Tesseract Check - Found**
```
GIVEN shutil.which('tesseract') returns '/usr/bin/tesseract'
WHEN check_tesseract_available() is called
THEN return True
```

**Test: Tesseract Check - Not Found**
```
GIVEN shutil.which('tesseract') returns None
WHEN check_tesseract_available() is called
THEN return False
```

**Test: Ollama Status - Command Not Found**
```
GIVEN shutil.which('ollama') returns None
WHEN get_ollama_status() is called
THEN return {'online': False, 'error_type': 'command_not_found', 'guidance': '...install link...'}
```

#### Integration Tests for GUI Components

**Test: Panel B GPU Update - Real Data**
```
GIVEN GPUMonitorThread started
AND pynvml available
WHEN gpu_updated signal emits value 45.0
THEN Panel B GPU usage displays "45%"
AND sparkline receives data point 0.45
```

**Test: Panel B GPU Update - N/A**
```
GIVEN GPUMonitorThread started
AND pynvml unavailable
WHEN gpu_updated signal emits value -1.0
THEN Panel B GPU usage displays "N/A"
AND sparkline is not updated
```

**Test: Settings Dialog OCR Warning**
```
GIVEN Tesseract not found on PATH
WHEN user enables OCR checkbox and clicks Save
THEN QMessageBox appears with warning text
AND settings are saved after dismissing dialog
```

**Test: Settings Dialog Test Connection Button**
```
GIVEN Ollama service is running
WHEN user clicks "Test Connection" button
THEN QMessageBox shows "Connection successful"
GIVEN Ollama service is stopped
WHEN user clicks "Test Connection" button
THEN QMessageBox shows "Connection failed: Start with: ollama serve"
```

**Test: Panel A Ollama Tooltip**
```
GIVEN Ollama probe returns offline with timeout error
WHEN mouse hovers over Panel A Ollama status label
THEN tooltip displays "Start with: ollama serve"
```

### Preservation Checking

**Goal**: Verify that all non-buggy inputs produce identical results to original code.

**Pseudocode:**
```
FOR ALL operation WHERE NOT (C1 OR C2 OR C3 OR C4) DO
  ASSERT originalCode(operation) = fixedCode(operation)
END FOR
```

**Testing Approach**: Run existing 84-test suite on fixed code. All tests must pass without modification.

**Specific Preservation Tests**:

**Test: Core Renaming - GPU Telemetry Disabled**
```
GIVEN pynvml unavailable
WHEN user scans files and approves renames
THEN renaming operations complete successfully
AND database records all operations correctly
```

**Test: Core Renaming - OCR Disabled**
```
GIVEN OCR toggle is OFF in settings
WHEN user analyzes image files
THEN analysis completes without calling Tesseract
AND rename suggestions generated based on other features
```

**Test: Panel Display - Non-GPU Metrics**
```
GIVEN GPU telemetry added
WHEN Panel B displays CPU and RAM metrics
THEN values match psutil readings exactly
AND sparklines render correctly
```

**Test: Settings Persistence - All Flags**
```
GIVEN user changes model, timeout, recursive, animations settings
WHEN settings dialog saves changes
THEN settings_v3.json contains all correct values
AND next app launch loads settings correctly
```

**Test: Smoke Test Pass-Through**
```
GIVEN all fixes applied
WHEN smoke_test.py runs against fixed code
THEN all smoke tests pass
AND no new warnings or errors logged
```

### Unit Tests

**New Tests** (in `tests/test_system_info.py`):
- `test_suppress_qt_warnings_on_windows()` - verify handler installation
- `test_suppress_qt_warnings_noop_on_linux()` - verify no-op on non-Windows
- `test_get_gpu_usage_mock_pynvml()` - mock successful GPU query
- `test_get_gpu_usage_import_error()` - mock pynvml ImportError
- `test_get_gpu_usage_nvml_error()` - mock NVML device error
- `test_check_tesseract_available_found()` - mock shutil.which success
- `test_check_tesseract_available_not_found()` - mock shutil.which None
- `test_get_ollama_status_online()` - mock urllib success
- `test_get_ollama_status_timeout()` - mock connection timeout
- `test_get_ollama_status_command_not_found()` - mock subprocess error

**Modified Tests** (in `tests/test_gui.py`):
- Update Panel B GPU tests to expect real updates instead of placeholder
- Add assertions for GPU sparkline data point counts

**Existing Tests** (no changes required):
- All 84 existing tests in `tests/` directory
- These tests cover core functionality and must continue passing

### Property-Based Tests

**Property: GPU Telemetry Monotonicity**
```
FOR ALL gpu_readings in range(0.0, 100.0):
  panel_b.update_gpu(gpu_readings)
  ASSERT sparkline.dataPoints[-1] == gpu_readings / 100.0
  ASSERT 0.0 <= sparkline.dataPoints[-1] <= 1.0
```

**Property: Settings Dialog Idempotence**
```
FOR ALL valid_settings_dict:
  dialog1 = SettingsDialog(valid_settings_dict)
  dialog1._save()
  saved1 = load_settings()
  
  dialog2 = SettingsDialog(saved1)
  dialog2._save()
  saved2 = load_settings()
  
  ASSERT saved1 == saved2  # Idempotent save/load
```

**Property: Telemetry Graceful Degradation**
```
FOR ALL telemetry_function in [get_gpu_usage, check_tesseract_available, get_ollama_status]:
  FOR ALL possible_exceptions in [ImportError, OSError, AttributeError]:
    mock telemetry_function to raise possible_exceptions
    result = call_function_safely(telemetry_function)
    ASSERT result == None OR result == False OR result['online'] == False
    ASSERT no_exception_propagated_to_main_thread()
```

### Integration Tests

**Test: Full Startup Sequence with All Telemetry**
1. Launch app with pynvml installed, Tesseract available, Ollama running
2. Verify Panel A shows Ollama ONLINE with model name
3. Verify Panel B shows real GPU percentage (not "—%")
4. Verify Panel B GPU sparkline updates every 1 second
5. Open settings dialog, enable OCR, click Save
6. Verify no warning appears (Tesseract is available)

**Test: Full Startup Sequence with No Telemetry**
1. Mock all telemetry to fail (pynvml unavailable, Tesseract missing, Ollama offline)
2. Launch app
3. Verify app loads without crashes
4. Verify Panel B GPU shows "N/A"
5. Verify Panel A Ollama shows "OFFLINE" with tooltip guidance
6. Open settings dialog, enable OCR, click Save
7. Verify warning message appears with Tesseract link

**Test: Settings Changes and Auto-Retry**
1. Launch app with Ollama offline
2. Verify Panel A shows "OFFLINE"
3. Start Ollama service in background
4. Open settings dialog, change host to same value, click Save
5. Verify Panel A auto-retries and shows "ONLINE" without restart

**Test: OCR Analysis with Missing Tesseract**
1. Enable OCR in settings (dismiss warning)
2. Scan folder with image files
3. Click "Analyze Files"
4. Verify analysis completes without crashes
5. Verify log contains "OCR failed (Tesseract may not be installed)"
6. Verify non-image files are still renamed correctly
