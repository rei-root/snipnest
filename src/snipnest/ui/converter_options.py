"""Параметры конвертации: формат, качество, разрешение, звук, метаданные.

Формат выбирается для каждого вида файла: у фото свой список, у звука свой,
у видео свой. Как и при загрузке, выбор помнится отдельно для каждого вида.

Параметры разложены по разделам, и показываются только разделы тех видов
файлов, что лежат в списке: лишнее видеть не надо, в этом весь смысл.

Подписи объясняют, что значит число: человек со стороны должен понимать,
что выбирает. Увеличение разрешения объяснено честно: нейросеть дорисовывает
детали, которых в оригинале не было, — и это написано рядом с переключателем.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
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
from ..convert.upscale import ENGINES, PLAIN_ENGINE
from ..settings import Settings
from .converter_presets import PRESETS, Preset

__all__ = ["ConverterOptionsWidget", "AUDIO_FROM_VIDEO", "FRAME_FROM_VIDEO"]

#: Особые значения в списке видео: не видео, а звук или кадр из видео.
AUDIO_FROM_VIDEO = "audio-from-video"
FRAME_FROM_VIDEO = "frame-from-video"

_SAMPLE_RATES = (0, 22050, 32000, 44100, 48000)

#: Минимальная высота поля ввода: ниже этого строка превращается в линию.
FIELD_MIN_HEIGHT = 28

#: Подсказка в пустом поле метаданных: пусто — значит не менять.
METADATA_PLACEHOLDER = "не менять — возьми из исходника"

#: Подпись пункта списка пресетов, который ничего не меняет.
NO_PRESET = "Без пресета"

#: Подпись обычного увеличения: деталей оно не добавляет.
PLAIN_CAPTION = "Увеличение растягивает файл: новых деталей оно не добавляет."

#: Подпись нейросетевого увеличения: сеть дорисовывает то, чего не было.
NEURAL_CAPTION = (
    "Нейросеть дорисовывает мелкие детали: в оригинале их не было. "
    "Мелкий текст и лица могут измениться. Работает только с фото."
)

#: Почему нейросетевое увеличение не годится для видео.
PHOTO_ONLY_REASON = "нейросетевое увеличение — только с фото"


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


class _ScaleRow(QWidget):
    """Ползунок и число рядом: во сколько раз увеличиваем.

    Ползунок целый, а множитель дробный, поэтому ползунок считает шагами
    по четверти, а число показывает точное значение.
    """

    #: Шаг множителя: четверть.
    STEP = 0.25

    def __init__(
        self,
        minimum: float,
        maximum: float,
        value: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(int(minimum / self.STEP), int(maximum / self.STEP))
        self._slider.setValue(self._steps(value))
        self._spin = QDoubleSpinBox(self)
        self._spin.setRange(minimum, maximum)
        self._spin.setSingleStep(self.STEP)
        self._spin.setDecimals(2)
        self._spin.setValue(value)
        self._slider.valueChanged.connect(self._on_slider)
        self._spin.valueChanged.connect(self._on_spin)
        layout.addWidget(self._slider, 1)
        layout.addWidget(self._spin)

    def _steps(self, value: float) -> int:
        """Значение в шагах ползунка."""
        return int(round(value / self.STEP))

    def _on_slider(self, steps: int) -> None:
        """Ползунок сдвинули — показать точное значение."""
        self._spin.setValue(steps * self.STEP)

    def _on_spin(self, value: float) -> None:
        """Число изменили — сдвинуть ползунок."""
        self._slider.setValue(self._steps(value))

    def value(self) -> float:
        """Текущий множитель."""
        return float(self._spin.value())

    def set_value(self, value: float) -> None:
        """Задать множитель."""
        self._spin.setValue(value)


class ConverterOptionsWidget(QWidget):
    """Параметры конвертации: разделы по видам файлов."""

    #: Владелец просит взять метаданные из исходного файла этого вида.
    take_metadata_requested = Signal(MediaKind)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._media_fields: dict[str, QLineEdit] = {}
        self._photo_fields: dict[str, QLineEdit] = {}
        self._shown_kinds: set[MediaKind] = set()
        self._engine_states: dict[str, str] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Пресет:", self))
        self._preset_combo = QComboBox(self)
        self._preset_combo.addItem(NO_PRESET, "")
        for preset in PRESETS:
            self._preset_combo.addItem(preset.title, preset.id)
        preset_row.addWidget(self._preset_combo, 1)
        layout.addLayout(preset_row)

        self._photo_target = self._make_target_combo(IMAGE_TARGETS)
        self._audio_target = self._make_target_combo(AUDIO_TARGETS)
        self._video_target = self._make_target_combo(VIDEO_TARGETS)
        self._video_target.addItem("Только звук из видео", AUDIO_FROM_VIDEO)
        self._video_target.addItem("Кадр из видео (картинка)", FRAME_FROM_VIDEO)

        self._quality = _QualityRow(1, 100, 90, self)
        self._crf = _QualityRow(0, 51, 23, self)
        self._bitrate = QSpinBox(self)
        self._bitrate.setRange(32, 320)
        self._bitrate.setSuffix(" кбит/с")
        self._bitrate.setValue(192)
        self._sample_rate = QComboBox(self)
        for rate in _SAMPLE_RATES:
            self._sample_rate.addItem("не менять" if rate == 0 else f"{rate} Гц", rate)
        self._volume = QDoubleSpinBox(self)
        self._volume.setRange(-12.0, 12.0)
        self._volume.setSuffix(" дБ")
        self._volume.setSingleStep(1.0)
        self._normalize = QCheckBox("Нормализовать громкость (loudnorm)", self)
        self._scale = QComboBox(self)
        self._scale.addItem("Не менять", "asis")
        self._scale.addItem("Увеличить во сколько-то раз", "factor")
        self._scale.addItem("По ширине, пикселей", "width")
        self._scale_factor = _ScaleRow(1.0, 4.0, 2.0, self)
        self._scale_width = QSpinBox(self)
        self._scale_width.setRange(16, 16384)
        self._scale_width.setValue(1920)

        self._photo_section = self._build_photo_section()
        self._audio_section = self._build_audio_section()
        self._video_section = self._build_video_section()
        self._scale_section = self._build_scale_section()
        self._media_metadata = self._build_media_metadata()
        self._photo_metadata = self._build_photo_metadata()

        for box in (
            self._photo_section,
            self._video_section,
            self._audio_section,
            self._scale_section,
            self._media_metadata,
            self._photo_metadata,
        ):
            layout.addWidget(box)
        layout.addStretch(1)

        self._scale.currentIndexChanged.connect(self._on_scale_changed)
        self._preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        self.show_kinds(set())

    # -- построение ---------------------------------------------------------

    def _make_target_combo(self, targets: tuple[TargetFormat, ...]) -> QComboBox:
        """Список форматов одного вида."""
        combo = QComboBox(self)
        for target in targets:
            combo.addItem(target.title, target.id)
        return combo

    def _build_photo_section(self) -> QGroupBox:
        """Раздел «Фото»: формат и качество сжатия."""
        box = QGroupBox("Фото", self)
        grid = QGridLayout(box)
        grid.addWidget(QLabel("Формат:", box), 0, 0)
        grid.addWidget(self._photo_target, 0, 1)
        grid.addWidget(QLabel("Качество сжатия (1–100):", box), 1, 0)
        grid.addWidget(self._quality, 1, 1)
        return box

    def _build_audio_section(self) -> QGroupBox:
        """Раздел «Звук»: формат, битрейт, частота, громкость."""
        box = QGroupBox("Звук", self)
        grid = QGridLayout(box)
        grid.addWidget(QLabel("Формат:", box), 0, 0)
        grid.addWidget(self._audio_target, 0, 1)
        grid.addWidget(QLabel("Битрейт:", box), 1, 0)
        grid.addWidget(self._bitrate, 1, 1)
        grid.addWidget(QLabel("Частота дискретизации:", box), 2, 0)
        grid.addWidget(self._sample_rate, 2, 1)
        grid.addWidget(QLabel("Громкость:", box), 3, 0)
        grid.addWidget(self._volume, 3, 1)
        grid.addWidget(self._normalize, 4, 1)
        return box

    def _build_video_section(self) -> QGroupBox:
        """Раздел «Видео»: формат и качество видео."""
        box = QGroupBox("Видео", self)
        grid = QGridLayout(box)
        grid.addWidget(QLabel("Формат:", box), 0, 0)
        grid.addWidget(self._video_target, 0, 1)
        grid.addWidget(QLabel("Качество (CRF, меньше — лучше):", box), 1, 0)
        grid.addWidget(self._crf, 1, 1)
        return box

    def _build_scale_section(self) -> QGroupBox:
        """Раздел «Разрешение»: оставить, увеличить или задать по ширине."""
        box = QGroupBox("Разрешение", self)
        layout = QVBoxLayout(box)
        row = QHBoxLayout()
        row.addWidget(self._scale, 1)
        layout.addLayout(row)

        factor_row = QHBoxLayout()
        factor_row.addWidget(QLabel("Во сколько раз:", box))
        factor_row.addWidget(self._scale_factor, 1)
        layout.addLayout(factor_row)

        width_row = QHBoxLayout()
        width_row.addWidget(QLabel("Ширина, пикселей:", box))
        width_row.addWidget(self._scale_width)
        layout.addLayout(width_row)

        self._engine_group = QButtonGroup(self)
        self._engine_group.setExclusive(True)
        self._engine_buttons: list[QRadioButton] = []
        for engine_id, title in (
            (PLAIN_ENGINE, "Обычное увеличение — интерполяция, деталей не добавляет"),
            ("span", ENGINES["span"].title),
            ("waifu2x", ENGINES["waifu2x"].title),
        ):
            button = QRadioButton(title, box)
            button.setProperty("engine", engine_id)
            self._engine_group.addButton(button)
            self._engine_buttons.append(button)
            layout.addWidget(button)
        self._engine_buttons[0].setChecked(True)

        self._hint = QLabel(PLAIN_CAPTION, box)
        self._hint.setWordWrap(True)
        layout.addWidget(self._hint)
        self._engine_group.buttonToggled.connect(self._on_engine_changed)
        return box

    def _build_media_metadata(self) -> QGroupBox:
        """Поля метаданных для звука и видео."""
        box = QGroupBox("Метаданные звука и видео", self)
        form = QFormLayout(box)
        for key, title in MEDIA_METADATA_FIELDS:
            field = QLineEdit(box)
            field.setMinimumHeight(FIELD_MIN_HEIGHT)
            field.setPlaceholderText(METADATA_PLACEHOLDER)
            self._media_fields[key] = field
            form.addRow(title + ":", field)
        self._media_take_button = QPushButton("Взять из исходного файла", box)
        self._media_take_button.clicked.connect(
            lambda: self.take_metadata_requested.emit(MediaKind.AUDIO)
        )
        form.addRow(self._media_take_button)
        return box

    def _build_photo_metadata(self) -> QGroupBox:
        """Поля метаданных для фото."""
        box = QGroupBox("Метаданные фото", self)
        form = QFormLayout(box)
        for key, title in PHOTO_METADATA_FIELDS:
            field = QLineEdit(box)
            field.setMinimumHeight(FIELD_MIN_HEIGHT)
            field.setPlaceholderText(METADATA_PLACEHOLDER)
            self._photo_fields[key] = field
            form.addRow(title + ":", field)
        self._photo_take_button = QPushButton("Взять из исходного файла", box)
        self._photo_take_button.clicked.connect(
            lambda: self.take_metadata_requested.emit(MediaKind.IMAGE)
        )
        form.addRow(self._photo_take_button)
        return box

    # -- движок увеличения ----------------------------------------------------

    def engine_id(self) -> str:
        """Выбранный движок: обычное увеличение, SPAN или waifu2x."""
        button = self._engine_group.checkedButton()
        if button is None:
            return PLAIN_ENGINE
        return str(button.property("engine"))

    def set_engine_id(self, engine_id: str) -> None:
        """Выбрать движок по идентификатору."""
        for button in self._engine_buttons:
            if str(button.property("engine")) == engine_id:
                button.setChecked(True)
                return
        self._engine_buttons[0].setChecked(True)

    def set_engine_states(self, states: Mapping[str, str]) -> None:
        """Состояния движков: пустая строка — движок готов, иначе причина.

        Недоступный движок выбрать нельзя, и рядом написано, почему.
        """
        self._engine_states = {str(key): str(value) for key, value in states.items()}
        self._refresh_engines()

    def _refresh_engines(self) -> None:
        """Пересчитать, какие движки можно выбрать."""
        photo_only = MediaKind.IMAGE not in self._shown_kinds
        for button in self._engine_buttons:
            engine_id = str(button.property("engine"))
            reason = self._engine_states.get(engine_id, "")
            if engine_id != PLAIN_ENGINE and photo_only:
                reason = PHOTO_ONLY_REASON
            button.setEnabled(reason == "")
            button.setToolTip(reason)
        chosen = self.engine_id()
        if chosen != PLAIN_ENGINE and not self._engine_button(chosen).isEnabled():
            self._engine_buttons[0].setChecked(True)

    def _engine_button(self, engine_id: str) -> QRadioButton:
        """Кнопка движка по идентификатору."""
        for button in self._engine_buttons:
            if str(button.property("engine")) == engine_id:
                return button
        return self._engine_buttons[0]

    def _on_engine_changed(self, _button: QRadioButton, checked: bool) -> None:
        """Подпись под переключателем — о том, что будет с картинкой."""
        if not checked:
            return
        if self.engine_id() == PLAIN_ENGINE:
            self._hint.setText(PLAIN_CAPTION)
        else:
            self._hint.setText(NEURAL_CAPTION)

    # -- состояние -----------------------------------------------------------

    def quality(self) -> int:
        """Качество сжатия фото."""
        return self._quality.value()

    def metadata_fields(self, kind: MediaKind) -> dict[str, QLineEdit]:
        """Поля метаданных для вида файла."""
        if kind is MediaKind.IMAGE:
            return self._photo_fields
        return self._media_fields

    def set_metadata(self, kind: MediaKind, values: dict[str, str]) -> int:
        """Заполнить поля метаданных. Вернуть, сколько полей заполнено.

        У фото нет поля «Название», а тег файла называется так: название
        исходника становится описанием фото.
        """
        fields = self.metadata_fields(kind)
        payload = dict(values)
        if kind is MediaKind.IMAGE and "description" not in payload:
            title = payload.get("title")
            if title:
                payload["description"] = title
        filled = 0
        for key, value in payload.items():
            field = fields.get(key)
            if field is None or not value:
                continue
            field.setText(value)
            filled += 1
        return filled

    def apply_preset(self, preset: Preset) -> None:
        """Применить набор параметров: формат, качество, битрейт."""
        self.set_target(preset.target, kind=preset.kind)
        if preset.quality is not None:
            self._quality.set_value(preset.quality)
        if preset.crf is not None:
            self._crf.set_value(preset.crf)
        if preset.bitrate is not None:
            self._bitrate.setValue(preset.bitrate)

    def _on_preset_changed(self, index: int) -> None:
        """Владелец выбрал набор: применяем его."""
        preset_id = str(self._preset_combo.itemData(index))
        if not preset_id:
            return
        for preset in PRESETS:
            if preset.id == preset_id:
                self.apply_preset(preset)
                return

    def show_kinds(self, kinds: set[MediaKind]) -> None:
        """Показать разделы только для этих видов файлов.

        Звуковые настройки нужны и видео: у ролика тоже есть дорожка звука.
        """
        self._shown_kinds = set(kinds)
        has_audio = bool(kinds & {MediaKind.AUDIO, MediaKind.VIDEO})
        self._photo_section.setVisible(MediaKind.IMAGE in kinds)
        self._audio_section.setVisible(has_audio)
        self._video_section.setVisible(MediaKind.VIDEO in kinds)
        self._scale_section.setVisible(bool(kinds & {MediaKind.IMAGE, MediaKind.VIDEO}))
        self._media_metadata.setVisible(has_audio)
        self._photo_metadata.setVisible(MediaKind.IMAGE in kinds)
        self._refresh_engines()

    def shown_kinds(self) -> set[MediaKind]:
        """Виды файлов, для которых показаны разделы."""
        return set(self._shown_kinds)

    def photo_section_visible(self) -> bool:
        """Показан ли раздел «Фото»."""
        return not self._photo_section.isHidden()

    def audio_section_visible(self) -> bool:
        """Показан ли раздел «Звук»."""
        return not self._audio_section.isHidden()

    def video_section_visible(self) -> bool:
        """Показан ли раздел «Видео»."""
        return not self._video_section.isHidden()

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
        return ConversionOptions(
            quality=self._quality.value(),
            crf=self._crf.value(),
            audio_bitrate=self._bitrate.value(),
            sample_rate=int(self._sample_rate.currentData()),
            volume_db=self._volume.value(),
            normalize_loudness=self._normalize.isChecked(),
            scale=self._scale_spec(kind),
            metadata=metadata,
        )

    def _scale_spec(self, kind: MediaKind = MediaKind.IMAGE) -> ScaleSpec:
        """Как меняется разрешение.

        Нейросетевое увеличение — только для фото: видео переводится как
        прежде, и подпись это говорит.
        """
        mode = str(self._scale.currentData())
        engine = self.engine_id() if kind is MediaKind.IMAGE else PLAIN_ENGINE
        if mode == "asis":
            return ScaleSpec(mode="asis")
        if mode == "width":
            return ScaleSpec(mode="width", width=self._scale_width.value(), engine=engine)
        return ScaleSpec(mode="factor", factor=self._scale_factor.value(), engine=engine)

    # -- настройки -----------------------------------------------------------

    def load_from_settings(self, settings: Settings) -> None:
        """Показать сохранённые настройки."""
        self._select(self._photo_target, settings.converter_image_target)
        self._select(self._audio_target, settings.converter_audio_target)
        self._select(self._video_target, settings.converter_video_target)
        self._quality.set_value(settings.converter_quality)
        self._crf.set_value(settings.converter_crf)
        self._bitrate.setValue(settings.converter_audio_bitrate)
        self._scale.setCurrentIndex(_scale_index(settings.converter_scale_mode))
        self._scale_factor.set_value(settings.converter_scale_factor)
        self._scale_width.setValue(settings.converter_scale_width)
        self.set_engine_id(settings.converter_scale_engine)
        self._on_scale_changed()

    def save_to_settings(self, settings: Settings) -> None:
        """Запомнить настройки: форматы и качество."""
        settings.converter_image_target = str(self._photo_target.currentData())
        settings.converter_audio_target = str(self._audio_target.currentData())
        settings.converter_video_target = str(self._video_target.currentData())
        settings.converter_quality = self._quality.value()
        settings.converter_crf = self._crf.value()
        settings.converter_audio_bitrate = self._bitrate.value()
        settings.converter_scale_mode = str(self._scale.currentData())
        settings.converter_scale_factor = self._scale_factor.value()
        settings.converter_scale_width = self._scale_width.value()
        settings.converter_scale_engine = self.engine_id()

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

    def _on_scale_changed(self) -> None:
        """Обновить поля, которые зависят от выбора разрешения."""
        mode = str(self._scale.currentData())
        self._scale_factor.setEnabled(mode == "factor")
        self._scale_width.setEnabled(mode == "width")


def _scale_index(mode: str) -> int:
    """Индекс пункта «Разрешение» по сохранённому режиму."""
    if mode == "factor":
        return 1
    if mode == "width":
        return 2
    return 0
