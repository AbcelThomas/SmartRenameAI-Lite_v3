# Bugfix Requirements Document

## Introduction

The SmartRenameAI Lite v3 Command Centre launches successfully with all 84 tests passing, but exhibits four cosmetic and telemetry limitations that degrade user experience: (1) PyQt6 emits a benign font warning to stderr on every Windows launch, (2) GPU monitoring displays placeholder text instead of real telemetry, (3) OCR settings toggle lacks validation for Tesseract installation, and (4) Ollama offline errors provide minimal actionable guidance. These issues do not break core functionality but impact polish, observability, and user guidance.

## Bug Analysis

### Current Behavior (Defect)

#### 1. Font Warning Noise

1.1 WHEN the application launches on Windows THEN the system emits stderr warning "QFontDatabase: Cannot find font directory" creating log noise

#### 2. GPU Monitoring Placeholder

1.2 WHEN Panel B AI Core Monitor displays GPU metrics THEN the system shows "—%" placeholder instead of actual telemetry

1.3 WHEN Panel B MiniSparkline widget renders GPU history THEN the system displays empty sparkline with no data

#### 3. OCR Validation Missing

1.4 WHEN the user enables "Enable OCR (requires Tesseract)" checkbox in settings THEN the system saves the setting without validating Tesseract availability

1.5 WHEN analysis runs with OCR enabled but Tesseract is not installed THEN the system may crash or fail without clear error guidance

#### 4. Ollama Offline Guidance Minimal

1.6 WHEN Ollama service is not reachable during connection probe THEN the system displays "OFFLINE" and "WARNING" states without actionable startup guidance

1.7 WHEN Ollama command is not found on the system THEN the system shows generic connection failure without installation link

1.8 WHEN user changes Ollama host in settings dialog THEN the system does not auto-retry connection requiring manual app restart

### Expected Behavior (Correct)

#### 1. Font Warning Suppression

2.1 WHEN the application launches on Windows THEN the system SHALL suppress PyQt6 font directory warnings in stderr output

#### 2. GPU Telemetry Integration

2.2 WHEN Panel B AI Core Monitor displays GPU metrics AND NVIDIA GPU with pynvml is available THEN the system SHALL display real GPU utilization percentage

2.3 WHEN Panel B MiniSparkline widget renders GPU history AND GPU telemetry is available THEN the system SHALL update sparkline with actual usage data

2.4 WHEN Panel B AI Core Monitor displays GPU metrics AND pynvml is unavailable or no NVIDIA GPU exists THEN the system SHALL display "N/A" gracefully without crashing

#### 3. OCR Validation and Guidance

2.5 WHEN the user enables "Enable OCR (requires Tesseract)" checkbox in settings THEN the system SHALL check if tesseract command is available on PATH

2.6 WHEN OCR is enabled but Tesseract is not found THEN the system SHALL display warning message "Tesseract not found. Install from: https://github.com/tesseract-ocr/tesseract"

2.7 WHEN analysis runs with OCR enabled but Tesseract fails THEN the system SHALL log clear error and continue analysis without OCR gracefully

#### 4. Enhanced Ollama Offline UX

2.8 WHEN Ollama service is not reachable during connection probe THEN the system SHALL display "OFFLINE" status with tooltip "Start with: ollama serve"

2.9 WHEN Ollama command is not found on the system THEN the system SHALL include installation link in log message and status tooltip

2.10 WHEN user saves Ollama host changes in settings dialog THEN the system SHALL auto-retry connection without requiring restart

2.11 WHEN settings dialog is open THEN the system SHALL provide "Test Connection" button for Ollama to verify connectivity on demand

### Unchanged Behavior (Regression Prevention)

#### Core Application Stability

3.1 WHEN the application launches with or without fixes THEN the system SHALL CONTINUE TO pass all 84 existing tests

3.2 WHEN any telemetry feature fails (GPU, OCR, Ollama) THEN the system SHALL CONTINUE TO operate core renaming functionality without crashes

#### Panel Display Functionality

3.3 WHEN Panel A displays Ollama status as ONLINE THEN the system SHALL CONTINUE TO show correct connection state and model information

3.4 WHEN Panel B displays AI Core Monitor metrics (CPU, RAM, threads) THEN the system SHALL CONTINUE TO show accurate non-GPU telemetry

3.5 WHEN Panel C displays file scanning results THEN the system SHALL CONTINUE TO populate file lists and statistics correctly

#### Settings Persistence

3.6 WHEN user modifies settings in the settings dialog THEN the system SHALL CONTINUE TO save and load all configuration values correctly

3.7 WHEN OCR toggle is disabled in settings THEN the system SHALL CONTINUE TO skip OCR processing during analysis

#### Analysis and Renaming Operations

3.8 WHEN user clicks "Analyze Files" with Ollama online THEN the system SHALL CONTINUE TO generate rename suggestions successfully

3.9 WHEN user approves and executes rename operations THEN the system SHALL CONTINUE TO perform file renames with rollback capability

3.10 WHEN smoke_test.py runs against the application THEN the system SHALL CONTINUE TO pass all smoke test validations
