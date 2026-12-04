"""Параметры конвертации: формат, качество, разрешение, звук, метаданные.

Формат выбирается для каждого вида файла: у фото свой список, у звука свой,
у видео свой. Как и при загрузке, выбор помнится отдельно для каждого вида.

Подписи объясняют, что значит число: человек со стороны должен понимать,
что выбирает.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QWidget,
)

from ..convert.plan import (
    MEDIA_METADATA_FIELDS,
    PHOTO_METADATA_FIELDS,
    ConversionOptions,
    ScaleSpec,
)
from ..convert.targets import (
    AUDIO_TARGETS,
    IMAGE_TARGETS,
    VIDEO_TARGETS,
    MediaKind,
    TargetFormat,
    target_by_id,
)
from ..settings import Settings

__all__ = ["ConverterOptionsWidget", "AUDIO_FROM_VIDEO", "FRAME_FROM_VIDEO"]

#: Особые значения в списке видео: не видео, а звук или кадр из видео.
AUDIO_FROM_VIDEO = "audio-from-video"
FRAME_FROM_VIDEO = "frame-from-video"

_SAMPLE_RATES = (0, 22050, 32000, 44100, 48000)


class _QualityRow(QWidget):
    """Число и ползунок рядом: значение видно и его можно тянуть."""

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(minimum, maximum)
        self._slider.setValue(value)
        self._spin = QSpinBox(self)
        self._spin.setRange(minimum, maximum)
        self._spin.setValue(value)
        self._slider.valueChanged.connect(self._spin.setValue)
        self._spin.valueChanged.connect(self._slider.setValue)
        layout.addWidget(self._slider, 1)
        layout.addWidget(self._spin)

    def value(self) -> int:
        """Текущее значение."""
        return self._spin.value()

    def set_value(self, value: int) -> None:
        """Задать значение."""
        self._spin.setValue(value)


class ConverterOptionsWidget(QGroupBox):
    """Выбор формата, качества, разрешения, звука и метаданных."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Параметры конвертации", parent)
        self._media_fields: dict[str, QLineEdit] = {}
        self._photo_fields: dict[str, QLineEdit] = {}

        grid = QGridLayout(self)

        self._photo_target = self._make_target_combo(IMAGE_TARGETS)
        self._audio_target = self._make_target_combo(AUDIO_TARGETS)
        self._video_target = self._make_target_combo(VIDEO_TARGETS)
        self._video_target.addItem("Только звук из видео", AUDIO_FROM_VIDEO)
        self._video_target.addItem("Кадр из видео (картинка)", FRAME_FROM_VIDEO)

        grid.addWidget(QLabel("Фото:"), 0, 0)
        grid.addWidget(self._photo_target, 0, 1)
        grid.addWidget(QLabel("Звук:"), 1, 0)
        grid.addWidget(self._audio_target, 1, 1)
        grid.addWidget(QLabel("Видео:"), 2, 0)
        grid.addWidget(self._video_target, 2, 1)

        self._quality = _QualityRow(1, 100, 90, self)
        grid.addWidget(QLabel("Качество сжатия (фото):"), 3, 0)
        grid.addWidget(self._quality, 3, 1)

        self._crf = _QualityRow(0, 51, 23, self)
        grid.addWidget(QLabel("Качество видео (CRF, меньше — лучше):"), 4, 0)
        grid.addWidget(self._crf, 4, 1)

        self._bitrate = QSpinBox(self)
        self._bitrate.setRange(32, 320)
        self._bitrate.setSuffix(" кбит/с")
        self._bitrate.setValue(192)
        grid.addWidget(QLabel("Битрейт звука:"), 5, 0)
        grid.addWidget(self._bitrate, 5, 1)

        self._sample_rate = QComboBox(self)
        for rate in _SAMPLE_RATES:
            self._sample_rate.addItem("не менять" if rate == 0 else f"{rate} Гц", rate)
        grid.addWidget(QLabel("Частота дискретизации:"), 6, 0)
        grid.addWidget(self._sample_rate, 6, 1)

        self._volume = QDoubleSpinBox(self)
        self._volume.setRange(-12.0, 12.0)
        self._volume.setSuffix(" дБ")
        self._volume.setSingleStep(1.0)
        grid.addWidget(QLabel("Громкость:"), 7, 0)
        grid.addWidget(self._volume, 7, 1)

        self._normalize = QCheckBox("Нормализовать громкость (loudnorm)", self)
        grid.addWidget(self._normalize, 8, 1)

        self._scale = QComboBox(self)
        self._scale.addItem("Не менять", "asis")
        self._scale.addItem("Увеличить в 2 раза", "factor")
        self._scale.addItem("Увеличить в 4 раза", "factor")
        self._scale.addItem("По ширине, пикселей", "width")
        self._scale_width = QSpinBox(self)
        self._scale_width.setRange(16, 16384)
        self._scale_width.setValue(1920)
        scale_box = QWidget(self)
        scale_layout = QHBoxLayout(scale_box)
        scale_layout.setContentsMargins(0, 0, 0, 0)
        scale_layout.addWidget(self._scale, 1)
        scale_layout.addWidget(self._scale_width)
        grid.addWidget(QLabel("Разрешение:"), 9, 0)
        grid.addWidget(scale_box, 9, 1)

        self._scale_hint = QLabel(
            "Увеличение растягивает файл: новых деталей оно не добавляет.",
            self,
        )
        self._scale_hint.setWordWrap(True)
        grid.addWidget(self._scale_hint, 10, 1)

        grid.addWidget(self._build_media_metadata(), 11, 0, 1, 2)
        grid.addWidget(self._build_photo_metadata(), 12, 0, 1, 2)

        self._output_dir = QLineEdit(self)
        self._output_dir.setPlaceholderText("рядом с оригиналом")
        choose_button = QPushButton("Выбрать папку…", self)
        choose_button.clicked.connect(self._choose_output_dir)
        output_box = QWidget(self)
        output_layout = QHBoxLayout(output_box)
        output_layout.setContentsMargins(0, 0, 0, 0)
        output_layout.addWidget(self._output_dir, 1)
        output_layout.addWidget(choose_button)
        grid.addWidget(QLabel("Папка результата:"), 13, 0)
        grid.addWidget(output_box, 13, 1)

        self._scale.currentIndexChanged.connect(self._on_target_changed)
        self._on_target_changed()

    # -- построение ---------------------------------------------------------

    def _make_target_combo(self, targets: tuple[TargetFormat, ...]) -> QComboBox:
        """Список форматов одного вида."""
        combo = QComboBox(self)
        for target in targets:
            combo.addItem(target.title, target.id)
        return combo

    def _build_media_metadata(self) -> QGroupBox:
        """Поля метаданных для звука и видео."""
        box = QGroupBox("Метаданные звука и видео", self)
        form = QFormLayout(box)
        for key, title in MEDIA_METADATA_FIELDS:
            field = QLineEdit(box)
            self._media_fields[key] = field
            form.addRow(title + ":", field)
        return box

    def _build_photo_metadata(self) -> QGroupBox:
        """Поля метаданных для фото."""
        box = QGroupBox("Метаданные фото", self)
        form = QFormLayout(box)
        for key, title in PHOTO_METADATA_FIELDS:
            field = QLineEdit(box)
            self._photo_fields[key] = field
            form.addRow(title + ":", field)
        return box

    # -- состояние -----------------------------------------------------------

    def target_for(self, kind: MediaKind) -> TargetFormat:
        """Целевой формат для файлов этого вида.

        У видео свой список, в котором есть и «только звук», и «кадр»:
        тогда берётся формат из списка звука или фото.
        """
        if kind is MediaKind.IMAGE:
            return self._selected(self._photo_target, IMAGE_TARGETS)
        if kind is MediaKind.AUDIO:
            return self._selected(self._audio_target, AUDIO_TARGETS)
        choice = self._video_target.currentData()
        if choice == AUDIO_FROM_VIDEO:
            return self._selected(self._audio_target, AUDIO_TARGETS)
        if choice == FRAME_FROM_VIDEO:
            return self._selected(self._photo_target, IMAGE_TARGETS)
        return self._selected(self._video_target, VIDEO_TARGETS)

    def set_target(self, format_id: str, kind: MediaKind = MediaKind.IMAGE) -> None:
        """Выбрать формат для файлов этого вида.

        Для видео формат другого вида выбирается через «только звук» и
        «кадр»: в списке видео эти пункты стоят рядом с видеоформатами.
        """
        if kind is MediaKind.VIDEO:
            target = target_by_id(format_id)
            if target is not None and target.kind is MediaKind.AUDIO:
                self._select(self._audio_target, format_id)
                self._video_target.setCurrentIndex(self._video_target.findData(AUDIO_FROM_VIDEO))
                return
            if target is not None and target.kind is MediaKind.IMAGE:
                self._select(self._photo_target, format_id)
                self._video_target.setCurrentIndex(self._video_target.findData(FRAME_FROM_VIDEO))
                return
            self._select(self._video_target, format_id)
            return
        combo = self._photo_target if kind is MediaKind.IMAGE else self._audio_target
        self._select(combo, format_id)

    def target_id(self, kind: MediaKind = MediaKind.IMAGE) -> str:
        """Идентификатор выбранного формата."""
        return self.target_for(kind).id

    def options(self, kind: MediaKind = MediaKind.IMAGE) -> ConversionOptions:
        """Параметры, выбранные владельцем.

        Поля метаданных берутся свои для каждого вида файла: у звука и видео
        одни, у фото другие.
        """
        metadata: dict[str, str] = {}
        if kind is MediaKind.IMAGE:
            metadata = {key: field.text() for key, field in self._photo_fields.items()}
        else:
            metadata = {key: field.text() for key, field in self._media_fields.items()}
        output = self._output_dir.text().strip()
        return ConversionOptions(
            quality=self._quality.value(),
            crf=self._crf.value(),
            audio_bitrate=self._bitrate.value(),
            sample_rate=int(self._sample_rate.currentData()),
            volume_db=self._volume.value(),
            normalize_loudness=self._normalize.isChecked(),
            scale=self._scale_spec(),
            metadata=metadata,
            output_dir=Path(output) if output else None,
        )

    def _scale_spec(self) -> ScaleSpec:
        """Как меняется разрешение."""
        mode = str(self._scale.currentData())
        if mode == "asis":
            return ScaleSpec(mode="asis")
        if mode == "width":
            return ScaleSpec(mode="width", width=self._scale_width.value())
        factor = 2.0 if self._scale.currentIndex() == 1 else 4.0
        return ScaleSpec(mode="factor", factor=factor)

    # -- настройки -----------------------------------------------------------

    def load_from_settings(self, settings: Settings) -> None:
        """Показать сохранённые настройки."""
        self._select(self._photo_target, settings.converter_image_target)
        self._select(self._audio_target, settings.converter_audio_target)
        self._select(self._video_target, settings.converter_video_target)
        self._quality.set_value(settings.converter_quality)
        self._crf.set_value(settings.converter_crf)
        self._bitrate.setValue(settings.converter_audio_bitrate)
        self._scale.setCurrentIndex(
            _scale_index(settings.converter_scale_mode, settings.converter_scale_factor),
        )
        self._scale_width.setValue(settings.converter_scale_width)
        self._output_dir.setText(settings.converter_output_dir)
        self._on_target_changed()

    def save_to_settings(self, settings: Settings) -> None:
        """Запомнить настройки: форматы, качество, папку результата."""
        settings.converter_image_target = str(self._photo_target.currentData())
        settings.converter_audio_target = str(self._audio_target.currentData())
        settings.converter_video_target = str(self._video_target.currentData())
        settings.converter_quality = self._quality.value()
        settings.converter_crf = self._crf.value()
        settings.converter_audio_bitrate = self._bitrate.value()
        settings.converter_scale_mode = str(self._scale.currentData())
        settings.converter_scale_factor = self._scale_spec().factor
        settings.converter_scale_width = self._scale_width.value()
        settings.converter_output_dir = self._output_dir.text().strip()

    # -- вспомогательное -----------------------------------------------------

    def _selected(self, combo: QComboBox, targets: tuple[TargetFormat, ...]) -> TargetFormat:
        """Формат, выбранный в списке."""
        chosen = target_by_id(str(combo.currentData()))
        if chosen is not None:
            return chosen
        return targets[0]

    def _select(self, combo: QComboBox, format_id: str) -> None:
        """Выбрать в списке формат по идентификатору."""
        index = combo.findData(format_id)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _choose_output_dir(self) -> None:
        """Выбрать папку для результата."""
        chosen = QFileDialog.getExistingDirectory(self, "Папка для результата")
        if chosen:
            self._output_dir.setText(chosen)

    def _on_target_changed(self) -> None:
        """Обновить поля, которые зависят от выбора."""
        self._scale_width.setEnabled(str(self._scale.currentData()) == "width")


def _scale_index(mode: str, factor: float) -> int:
    """Индекс пункта «Разрешение» по сохранённому режиму."""
    if mode == "factor":
        return 1 if factor <= 3.0 else 2
    if mode == "width":
        return 3
    return 0
