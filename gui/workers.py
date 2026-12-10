# pyright: reportCallIssue=false
# (PyQt6 stub quirk: pyqtSignal(int, ...) is flagged as missing "arguments"; it is valid at runtime.)
"""Background threads so the UI stays responsive during AI analysis."""

from PyQt6.QtCore import QThread, pyqtSignal


class AnalyzeThread(QThread):
    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object)  # AnalysisReport
    failed = pyqtSignal(str)

    def __init__(self, pipeline, folder, recursive, move_duplicates):
        super().__init__()
        self._args = (pipeline, folder, recursive, move_duplicates)

    def run(self):
        pipeline, folder, recursive, move_duplicates = self._args
        try:
            report = pipeline.analyze_folder(
                folder,
                recursive=recursive,
                move_duplicates=move_duplicates,
                progress=lambda done, total, msg: self.progress.emit(done, total, msg),
                should_cancel=self.isInterruptionRequested,
            )
            self.finished_ok.emit(report)
        except Exception as exc:  # surfaced to the user, never swallowed
            self.failed.emit(f"{exc.__class__.__name__}: {exc}")


class ExecuteThread(QThread):
    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object)  # list[ExecutionResult]
    failed = pyqtSignal(str)

    def __init__(self, pipeline, operation_ids):
        super().__init__()
        self._pipeline = pipeline
        self._ids = operation_ids

    def run(self):
        try:
            results = self._pipeline.execute_approved(
                self._ids,
                progress=lambda done, total, msg: self.progress.emit(done, total, msg),
            )
            self.finished_ok.emit(results)
        except Exception as exc:
            self.failed.emit(f"{exc.__class__.__name__}: {exc}")
