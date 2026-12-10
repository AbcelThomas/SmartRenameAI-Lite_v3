# Implementation Plan

## Overview

This task list implements fixes for four telemetry and polish issues in the Command Centre: (1) PyQt6 font warnings on Windows, (2) GPU telemetry placeholder, (3) missing OCR validation, and (4) minimal Ollama offline guidance. The workflow follows exploratory bug condition testing, preservation testing, then implementation with validation.

---

## Exploration Phase

- [ ] 1. Write bug condition exploration tests (BEFORE implementing fixes)
  - **Property 1: Bug Condition** - Command Centre Telemetry Bugs
  - **CRITICAL**: These tests MUST FAIL on unfixed code - failure confirms the bugs exist
  - **DO NOT attempt to fix the tests or the code when they fail**
  - **NOTE**: These tests encode the expected behavior - they will validate the fixes when they pass after implementation
  - **GOAL**: Surface counterexamples that demonstrate the bugs exist
  - **Scoped PBT Approach**: Use concrete failing cases for each of the 4 bug conditions
  
  ### Bug 1: Font Warning Noise (C1)
  - Test that application launch on Windows produces stderr containing "QFontDatabase: Cannot find font directory"
  - Capture stderr output during QApplication initialization
  - Assert warning is present in unfixed code
  - Document: "Font warning appears in stderr on Windows launch"
  
  ### Bug 2: GPU Telemetry Placeholder (C2)
  - Test that Panel B GPU usage shows "—%" when NVIDIA GPU and pynvml are available (mocked)
  - Mock system to simulate GPU availability
  - Assert Panel B displays placeholder instead of real metrics
  - Document: "GPU shows placeholder '—%' despite mocked GPU availability"
  
  ### Bug 3: OCR Validation Missing (C3)
  - Test that enabling OCR checkbox with Tesseract unavailable does NOT show warning
  - Mock shutil.which('tesseract') to return None
  - Enable OCR checkbox in settings dialog and trigger save
  - Assert no QMessageBox warning appears in unfixed code
  - Document: "No validation warning when enabling OCR without Tesseract"
  
  ### Bug 4: Ollama Offline Guidance Minimal (C4)
  - Test that Ollama offline status provides no tooltip guidance
  - Mock Ollama connection failure
  - Inspect Panel A status row for tooltip content
  - Assert tooltip is empty or generic in unfixed code
  - Document: "Ollama offline status has no actionable guidance tooltip"
  
  - Run tests on UNFIXED code
  - **EXPECTED OUTCOME**: Tests FAIL (this is correct - it proves the bugs exist)
  - Document all counterexamples found to understand root causes
  - Mark task complete when tests are written, run, and failures are documented
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8_

---

## Preservation Phase

- [ ] 2. Write preservation property tests (BEFORE implementing fixes)
  - **Property 2: Preservation** - Core Functionality Unchanged
  - **IMPORTANT**: Follow observation-first methodology
  - Observe behavior on UNFIXED code for non-buggy operations
  - Write property-based tests capturing observed behavior patterns from Preservation Requirements
  - Property-based testing generates many test cases for stronger guarantees
  
  ### Existing Test Suite Integrity
  - Run all 84 existing tests on UNFIXED code
  - Observe: All tests pass with current codebase
  - Property: All 84 tests MUST continue passing after fixes applied
  
  ### Core Renaming Without Telemetry
  - Test: File scanning, analysis, and rename operations work when telemetry unavailable
  - Observe: Renaming succeeds on unfixed code with mocked telemetry failures
  - Property: Core functionality independent of GPU/OCR/Ollama telemetry state
  
  ### Panel Display Non-GPU Metrics
  - Test: CPU and RAM telemetry in Panel B displays correctly
  - Observe: Existing CPU/RAM metrics work correctly on unfixed code
  - Property: Non-GPU telemetry continues working after GPU telemetry added
  
  ### Settings Persistence All Flags
  - Test: Settings save/load works for all configuration values
  - Observe: Settings dialog correctly persists model, timeout, recursive, animations on unfixed code
  - Property: Settings persistence unchanged by telemetry validation additions
  
  ### Smoke Test Pass-Through
  - Test: smoke_test.py runs successfully
  - Observe: Smoke test passes on unfixed code
  - Property: Smoke test continues passing after all fixes applied
  
  - Run tests on UNFIXED code
  - **EXPECTED OUTCOME**: Tests PASS (this confirms baseline behavior to preserve)
  - Mark task complete when tests are written, run, and passing on unfixed code
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10_

---

## Implementation Phase

- [ ] 3. Create utils/system_info.py module with telemetry functions

  - [ ] 3.1 Create utils/ directory if it doesn't exist
    - Create `utils/` folder in workspace root
    - Create `utils/__init__.py` empty file
    - _Requirements: 2.1, 2.2, 2.4, 2.5, 2.8, 2.9_

  - [ ] 3.2 Implement get_gpu_usage() function
    - Import pynvml with try/except ImportError handling
    - Query primary GPU using nvmlDeviceGetUtilizationRates()
    - Return float percentage (0.0-100.0) on success
    - Return None if pynvml unavailable or no NVIDIA GPU found
    - Handle all NVML exceptions gracefully
    - _Bug_Condition: isBugCondition2 where GPU available but shows placeholder_
    - _Expected_Behavior: Returns actual GPU percentage when available, None otherwise_
    - _Preservation: Does not affect core renaming or other telemetry_
    - _Requirements: 2.2, 2.3, 2.4_

  - [ ] 3.3 Implement check_tesseract_available() function
    - Use shutil.which('tesseract') for cross-platform check
    - Return True if tesseract command found on PATH
    - Return False otherwise
    - No exceptions raised
    - _Bug_Condition: isBugCondition3 where OCR enabled without validation_
    - _Expected_Behavior: Returns True/False indicating Tesseract availability_
    - _Preservation: Does not modify PATH or system state_
    - _Requirements: 2.5, 2.6_

  - [ ] 3.4 Implement get_ollama_status() function
    - Check if 'ollama' command exists using shutil.which()
    - If not found, return {'online': False, 'error_type': 'command_not_found', 'guidance': 'Install from: https://ollama.com/download'}
    - If found, probe ollama service with timeout
    - On timeout, return {'online': False, 'error_type': 'timeout', 'guidance': 'Start with: ollama serve'}
    - On success, return {'online': True, 'error_type': None, 'guidance': ''}
    - _Bug_Condition: isBugCondition4 where Ollama offline with no guidance_
    - _Expected_Behavior: Returns detailed status with actionable guidance_
    - _Preservation: Does not modify Ollama installation or configuration_
    - _Requirements: 2.8, 2.9_

  - [ ] 3.5 Implement suppress_qt_font_warnings() function
    - Check sys.platform == 'win32' (Windows only)
    - If Windows, install Qt message handler using qInstallMessageHandler()
    - Custom handler filters out messages containing "QFontDatabase: Cannot find font directory"
    - All other Qt messages pass through unchanged
    - If not Windows, function is no-op
    - _Bug_Condition: isBugCondition1 where Windows launch emits font warnings_
    - _Expected_Behavior: Font warnings suppressed on Windows, other warnings preserved_
    - _Preservation: Does not affect font rendering or other Qt subsystems_
    - _Requirements: 2.1_

- [ ] 4. Add Qt message handler to app/desktop_main.py

  - [ ] 4.1 Import suppress_qt_font_warnings
    - Add import at top of file: `from utils.system_info import suppress_qt_font_warnings`
    - Add import for sys.platform if not present
    - _Requirements: 2.1_

  - [ ] 4.2 Call suppression before QApplication init
    - Add call before `app = QApplication(sys.argv)` line
    - Only call on Windows: `if sys.platform == 'win32': suppress_qt_font_warnings()`
    - Verify placement doesn't affect QApplication initialization
    - _Bug_Condition: isBugCondition1 font warnings in stderr_
    - _Expected_Behavior: No font warnings in stderr on Windows launches_
    - _Preservation: QApplication initialization unchanged, all existing behavior preserved_
    - _Requirements: 2.1_

- [ ] 5. Implement GPUMonitorThread worker

  - [ ] 5.1 Add GPUMonitorThread class to gui/command_centre/workers.py
    - Inherit from QThread
    - Define signal: `gpu_updated = pyqtSignal(float)`
    - Implement run() method with 1-second polling loop
    - Call get_gpu_usage() in loop
    - Emit gpu_updated(-1.0) if get_gpu_usage() returns None (N/A state)
    - Emit gpu_updated(percentage) if returns valid float
    - Implement stop() method with flag to exit loop cleanly
    - _Bug_Condition: isBugCondition2 where GPU shows placeholder_
    - _Expected_Behavior: Emits real GPU data when available, -1.0 when unavailable_
    - _Preservation: Does not interfere with existing workers (CPU/RAM telemetry)_
    - _Requirements: 2.2, 2.3, 2.4_

- [ ] 6. Wire GPU telemetry to Panel B

  - [ ] 6.1 Update panel_b.py update_gpu() method
    - Modify signature: `def update_gpu(self, pct: float) -> None:`
    - Handle pct < 0 (N/A case): set value to "N/A", skip sparkline update
    - Handle pct >= 0 (valid data): set value to f"{pct:.0f}%", push pct/100.0 to sparkline
    - Verify MiniSparkline handles 0.0-1.0 range correctly
    - _Bug_Condition: isBugCondition2 GPU placeholder_
    - _Expected_Behavior: Displays real percentage or "N/A" appropriately_
    - _Preservation: Panel B layout unchanged, CPU/RAM updates continue working_
    - _Requirements: 2.2, 2.3, 2.4_

  - [ ] 6.2 Instantiate and connect GPUMonitorThread in main_window.py
    - Import GPUMonitorThread from .workers
    - In __init__, create: `self._gpu_worker = GPUMonitorThread()`
    - Connect signal: `self._gpu_worker.gpu_updated.connect(self._panel_b.update_gpu)`
    - Start worker: `self._gpu_worker.start()`
    - In closeEvent(), stop worker: `self._gpu_worker.stop(); self._gpu_worker.wait()`
    - Place after existing CPU/RAM telemetry setup
    - _Bug_Condition: isBugCondition2 no GPU polling mechanism_
    - _Expected_Behavior: GPU telemetry updates Panel B every 1 second_
    - _Preservation: Existing telemetry workers (CPU/RAM) unchanged_
    - _Requirements: 2.2, 2.3, 2.4_

- [ ] 7. Add OCR validation to settings dialog

  - [ ] 7.1 Import validation function
    - Add import: `from utils.system_info import check_tesseract_available`
    - Import QMessageBox if not already imported
    - _Requirements: 2.5, 2.6_

  - [ ] 7.2 Add validation in _save() method
    - After OCR checkbox state changes, check: `if self._ocr_chk.isChecked() and not check_tesseract_available():`
    - Display QMessageBox.warning with title "Tesseract Not Found"
    - Message: "Tesseract is not installed or not on PATH.\n\nInstall from: https://github.com/tesseract-ocr/tesseract"
    - Still save setting (user may install later)
    - _Bug_Condition: isBugCondition3 OCR enabled without Tesseract_
    - _Expected_Behavior: Warning shown with installation link_
    - _Preservation: Settings save/load logic unchanged, OCR toggle functionality preserved_
    - _Requirements: 2.5, 2.6_

  - [ ] 7.3 Add OCR error handling in analysis engines
    - Locate OCR call in engines/text_engine.py or engines/image_engine.py
    - Wrap pytesseract.image_to_string() in try/except
    - On exception, log error: "OCR failed (Tesseract may not be installed): {e}"
    - Log installation link: "Install Tesseract from: https://github.com/tesseract-ocr/tesseract"
    - Return empty string or skip OCR gracefully
    - Continue analysis with other features
    - _Bug_Condition: isBugCondition3 OCR enabled but Tesseract fails_
    - _Expected_Behavior: Clear error logged, analysis continues without crash_
    - _Preservation: Non-OCR analysis features unchanged_
    - _Requirements: 2.7_

- [ ] 8. Enhance Ollama offline guidance in panels and status

  - [ ] 8.1 Add tooltip support to _StatusRow in panel_a.py
    - Add method: `def set_tooltip(self, tooltip: str) -> None:`
    - Implementation: `self._value_lbl.setToolTip(tooltip)`
    - _Requirements: 2.8, 2.9_

  - [ ] 8.2 Update update_ollama() method in panel_a.py SystemOverviewPanel
    - Add tooltip parameter: `def update_ollama(self, online: bool, tooltip: str = "", model: str = "—") -> None:`
    - If tooltip provided, call: `self._ollama_status.set_tooltip(tooltip)`
    - Set status: "online" if online else "offline"
    - Set label: "ONLINE" if online else "OFFLINE"
    - _Bug_Condition: isBugCondition4 Ollama offline with no guidance_
    - _Expected_Behavior: Tooltip displays actionable guidance_
    - _Preservation: Status display logic unchanged, existing online/offline behavior preserved_
    - _Requirements: 2.8, 2.9_

  - [ ] 8.3 Enhance ollama_client.py error reporting
    - Update list_installed() to return tuple: (set[str] | None, str | None)
    - First element: model names or None
    - Second element: error message with guidance or None
    - Check if 'ollama' command exists using shutil.which()
    - If not found, return (None, "Command not found. Install from: https://ollama.com/download")
    - If timeout, return (None, "Connection timeout. Start with: ollama serve")
    - On success, return (model_set, None)
    - _Bug_Condition: isBugCondition4 generic error messages_
    - _Expected_Behavior: Detailed error with actionable guidance_
    - _Preservation: Existing success path unchanged, model enumeration logic preserved_
    - _Requirements: 2.8, 2.9_

  - [ ] 8.4 Add "Test Connection" button to settings dialog
    - In _build_ui(), add QPushButton next to Ollama host field
    - Button text: "Test Connection"
    - Connect to new method: `_test_ollama_connection()`
    - Method probes Ollama using get_ollama_status()
    - Display QMessageBox with result: "Connection successful" or error with guidance
    - _Bug_Condition: isBugCondition4 no on-demand connection test_
    - _Expected_Behavior: User can test Ollama connectivity from settings_
    - _Preservation: Settings dialog layout and functionality unchanged_
    - _Requirements: 2.11_

  - [ ] 8.5 Add auto-retry on host change
    - In _save(), detect if Ollama host value changed
    - If changed, trigger connection re-probe
    - Emit signal to main window to update Panel A status
    - User sees updated status without app restart
    - _Bug_Condition: isBugCondition4 host change requires restart_
    - _Expected_Behavior: Auto-retry connection after host change_
    - _Preservation: Settings save logic unchanged_
    - _Requirements: 2.10_

- [ ] 9. Write tests for all telemetry features

  - [ ] 9.1 Create tests/test_system_info.py
    - Test suppress_qt_font_warnings() on Windows (mock qInstallMessageHandler)
    - Test suppress_qt_font_warnings() on Linux/macOS (verify no-op)
    - Test get_gpu_usage() with mocked pynvml success (verify 0.0-100.0)
    - Test get_gpu_usage() with ImportError (verify None returned)
    - Test get_gpu_usage() with NVML device error (verify None returned)
    - Test check_tesseract_available() with shutil.which returning path (verify True)
    - Test check_tesseract_available() with shutil.which returning None (verify False)
    - Test get_ollama_status() online case (verify {'online': True})
    - Test get_ollama_status() timeout case (verify guidance includes "ollama serve")
    - Test get_ollama_status() command not found (verify guidance includes install link)
    - _Requirements: 2.1, 2.2, 2.4, 2.5, 2.8, 2.9_

  - [ ] 9.2 Update tests/test_gui.py for GPU telemetry
    - Add test for Panel B update_gpu() with valid percentage (verify display and sparkline)
    - Add test for Panel B update_gpu() with -1.0 (verify "N/A" display)
    - Add test for GPUMonitorThread signal emission (mock get_gpu_usage)
    - _Requirements: 2.2, 2.3, 2.4_

  - [ ] 9.3 Add tests for settings dialog validation
    - Test OCR checkbox warning when Tesseract unavailable (mock shutil.which)
    - Test OCR checkbox no warning when Tesseract available
    - Test "Test Connection" button with Ollama online (mock connection success)
    - Test "Test Connection" button with Ollama offline (mock connection failure)
    - _Requirements: 2.5, 2.6, 2.11_

  - [ ] 9.4 Verify all 84 existing tests still pass
    - Run pytest on tests/ directory
    - Confirm all tests pass without modification
    - _Bug_Condition: Preservation requirement_
    - _Expected_Behavior: All existing tests pass_
    - _Preservation: Core test suite integrity maintained_
    - _Requirements: 3.1_

- [ ] 10. Run final verification

  - [ ] 10.1 Verify bug condition exploration test now passes
    - **Property 1: Expected Behavior** - Command Centre Telemetry Fixed
    - **IMPORTANT**: Re-run the SAME test from task 1 - do NOT write a new test
    - The test from task 1 encodes the expected behavior
    - When this test passes, it confirms the expected behavior is satisfied
    - Run bug condition exploration test from step 1
    - **EXPECTED OUTCOME**: Test PASSES (confirms bugs are fixed)
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11_

  - [ ] 10.2 Verify preservation tests still pass
    - **Property 2: Preservation** - Core Functionality Unchanged
    - **IMPORTANT**: Re-run the SAME tests from task 2 - do NOT write new tests
    - Run preservation property tests from step 2
    - **EXPECTED OUTCOME**: Tests PASS (confirms no regressions)
    - Confirm all tests still pass after fix (no regressions)
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10_

  - [ ] 10.3 Run all 84 existing tests
    - Execute: `pytest tests/ -v`
    - Verify all tests pass
    - No test expectations modified
    - No test code changed (except for new test files)
    - _Requirements: 3.1_

  - [ ] 10.4 Run smoke test
    - Execute: `python smoke_test.py`
    - Verify all smoke test validations pass
    - No new warnings or errors in log output
    - _Requirements: 3.10_

- [ ] 11. Checkpoint - Ensure all tests pass and telemetry functional
  - Verify all exploration tests now pass (bug conditions fixed)
  - Verify all preservation tests still pass (no regressions)
  - Verify 84 existing tests pass
  - Verify smoke test passes
  - Manual verification: Launch app on Windows, verify no font warnings
  - Manual verification: Launch app with NVIDIA GPU, verify real GPU metrics in Panel B
  - Manual verification: Enable OCR without Tesseract, verify warning appears
  - Manual verification: Stop Ollama, verify Panel A shows tooltip with guidance
  - Ensure all tests pass, ask the user if questions arise.

---

## Task Summary

**Total Tasks**: 11 main tasks, 29 sub-tasks

**Estimated Effort**:
- Task 1 (Exploration Tests): 3-4 hours
- Task 2 (Preservation Tests): 2-3 hours
- Task 3 (utils/system_info.py): 2-3 hours
- Task 4 (Qt message handler): 30 minutes
- Task 5 (GPUMonitorThread): 1-2 hours
- Task 6 (Panel B wiring): 1 hour
- Task 7 (OCR validation): 1-2 hours
- Task 8 (Ollama guidance): 2-3 hours
- Task 9 (Test suite): 3-4 hours
- Task 10 (Verification): 1-2 hours
- Task 11 (Checkpoint): 1 hour

**Total Estimated Effort**: 18-26 hours

**Critical Path**:
1. Exploration tests (identify bugs)
2. Preservation tests (establish baseline)
3. utils/system_info.py (foundation for all telemetry)
4. Individual component fixes (can be parallelized)
5. Test suite completion
6. Final verification

**Dependencies**:
- Tasks 3-8 depend on tasks 1-2 (exploration and preservation first)
- Task 6 depends on task 5 (GPUMonitorThread before wiring)
- Task 9 depends on tasks 3-8 (test implementations after features)
- Task 10 depends on task 9 (verification after tests complete)
