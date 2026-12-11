"""Problems that ``core`` reports: codes with params and a location, never text (decision 0009).

The message and hint of each code live in the catalogs in ``i18n/``, in every language; the UI,
the CLI and the MCP server render them. ``core`` reports every problem it finds as an ``Issue``
value: it never raises for something wrong in a project.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from uuid import UUID

type ParamScalar = str | int | float | bool
# Lists (pins, allowed values) stay tuples: the UI joins them for the user's language.
type ParamValue = ParamScalar | tuple[ParamScalar, ...]


class CoreErrorCode(StrEnum):
    """Every code ``core`` can report, each with its params. Renaming one breaks the contract."""

    FILE_NOT_UTF8 = "file.not_utf8"
    FILE_INVALID_TEXT = "file.invalid_text"  # half a character: a surrogate without its pair
    FILE_INVALID_JSON = "file.invalid_json"  # line, column
    FILE_TOO_NESTED = "file.too_nested"  # max: lists and objects inside one another
    FILE_DUPLICATE_KEY = "file.duplicate_key"  # key
    FILE_NOT_AN_OBJECT = "file.not_an_object"
    FILE_NOT_IN_FORMAT = "file.not_in_format"  # (warning) a file of no project type, ignored
    PROJECT_MANIFEST_MISSING = "project.manifest_missing"
    ID_DUPLICATE = "id.duplicate"  # id
    REF_UNKNOWN = "ref.unknown"  # field, id
    REF_WRONG_KIND = "ref.wrong_kind"  # field, id
    # Constants, variables and the scopes of their names (decision 0005).
    NAME_REDEFINED = "name.redefined"  # name, other (the path that already defines it)
    NAME_RESERVED = "name.reserved"  # name (a word of the condition language)
    NAME_UNKNOWN = "name.unknown"  # name
    NAME_NOT_EXPORTED = "name.not_exported"  # name
    NAME_NOT_A_VARIABLE = "name.not_a_variable"  # name
    NAME_NOT_A_VALUE = "name.not_a_value"  # name: an element parameter where a value goes
    NAME_UNUSED = "name.unused"  # (warning) name
    VALUE_EXPECTED_NUMBER = "value.expected_number"  # field
    VALUE_EXPECTED_INTEGER = "value.expected_integer"  # field
    VALUE_EXPECTED_BOOLEAN = "value.expected_boolean"  # field
    VALUE_EXPECTED_TEXT = "value.expected_text"  # field
    VARIABLE_LIMITS_INVALID = "variable.limits_invalid"  # name, min, max
    VARIABLE_INITIAL_OUT_OF_RANGE = "variable.initial_out_of_range"  # name, initial
    VARIABLE_STEP_INVALID = "variable.step_invalid"  # name, step
    VARIABLE_NOT_NUMERIC = "variable.not_numeric"  # name
    VARIABLE_SET_OUT_OF_RANGE = "variable.set_out_of_range"  # name, value
    # A condition (decision 0028): what cannot be read, and what does not fit.
    EXPRESSION_SYNTAX = "expression.syntax"  # position, found
    EXPRESSION_SINGLE_EQUALS = "expression.single_equals"  # position
    EXPRESSION_DECIMAL_COMMA = "expression.decimal_comma"  # position
    EXPRESSION_SINGLE_QUOTES = "expression.single_quotes"  # position
    EXPRESSION_WORD_CASE = "expression.word_case"  # position, found, word
    EXPRESSION_TOO_LONG = "expression.too_long"  # max
    EXPRESSION_TOO_DEEP = "expression.too_deep"  # max
    EXPRESSION_EXPECTED_NUMBER = "expression.expected_number"  # operator
    EXPRESSION_EXPECTED_BOOLEAN = "expression.expected_boolean"  # operator
    EXPRESSION_NOT_COMPARABLE = "expression.not_comparable"  # operator
    EXPRESSION_DIVISION_BY_ZERO = "expression.division_by_zero"  # operator
    EXPRESSION_CONSTANT_TOO_LARGE = "expression.constant_too_large"  # name
    EXPRESSION_NOT_A_CONDITION = "expression.not_a_condition"
    EXPRESSION_PROGRAM_INVALID = "expression.program_invalid"  # in a package
    # Components: sequences with parameters, included with arguments.
    ARGUMENT_MISSING = "argument.missing"  # parameter
    ARGUMENT_DUPLICATE = "argument.duplicate"  # parameter
    ARGUMENT_EXPECTED_ELEMENT = "argument.expected_element"  # parameter
    ARGUMENT_EXPECTED_VALUE = "argument.expected_value"  # parameter
    SEQUENCE_INCLUDES_ITSELF = "sequence.includes_itself"  # sequence
    SEQUENCE_CYCLE = "sequence.cycle"  # sequence, chain
    # A sequence holds only when it is started on its own: a block ends with its last clip.
    BLOCK_HOLD_IGNORED = "block.hold_ignored"  # (warning) sequence, including
    TRACK_CLIPS_OVERLAP = "track.clips_overlap"  # element, atMs
    SEQUENCE_MAY_OVERLAP = "sequence.may_overlap"  # (warning) sequence, other, element
    # On an element only one sequence can use at a time (its driver is exclusive).
    SEQUENCE_EXCLUSIVE_ELEMENT_SHARED = "sequence.exclusive_element_shared"  # the same params
    # An instant clip that is the last thing of its sequence, which does not hold: never seen.
    CLIP_INSTANT_AT_END = "clip.instant_at_end"  # (warning) sequence, element, action
    # The same, reported at the block that gives a component its element: its own hint.
    BLOCK_INSTANT_AT_END = "block.instant_at_end"  # (warning) sequence, element, action
    # A clip that moves its element (a fade) and then gives it back to an instant command that
    # asks for another state: the element jumps there.
    CLIP_RETURNS_TO_INSTANT = "clip.returns_to_instant"  # (warning) element, action, standing
    # Clips against the driver of their element (decision 0016): its actions and their
    # parameters; and the configuration of an element against the same driver.
    TRACK_ELEMENT_WITHOUT_ACTIONS = "track.element_without_actions"  # element
    SCHEDULE_WINDOW_EMPTY = "schedule.window_empty"  # from
    AUTOMATION_DURING_WITHOUT_WINDOWS = "automation.during_without_windows"  # schedule
    PROJECT_TIME_ZONE_MISSING = "project.time_zone_missing"
    PROJECT_TIME_ZONE_UNKNOWN = "project.time_zone_unknown"  # timeZone
    EVENT_TRIGGER_UNAVAILABLE = "event.trigger_unavailable"  # element, trigger, available
    TRACK_ELEMENT_WITHOUT_DRIVER = "track.element_without_driver"  # element, type
    ACTION_UNKNOWN = "action.unknown"  # action, element, available
    ACTION_PARAM_UNKNOWN = "action.param_unknown"  # action, element, parameter
    ACTION_PARAM_DUPLICATE = "action.param_duplicate"  # action, element, parameter
    ACTION_PARAM_MISSING = "action.param_missing"  # action, element, parameter
    ACTION_PARAM_OUT_OF_RANGE = "action.param_out_of_range"  # ... parameter, min, max
    ACTION_PARAM_NOT_ALLOWED = "action.param_not_allowed"  # ... parameter, allowed
    # A variable that may take a value the parameter does not: its limits are not within.
    ACTION_PARAM_VARIABLE_UNLIMITED = "action.param_variable_unlimited"  # ... name, min, max
    ACTION_PARAM_VARIABLE_CHOICES = "action.param_variable_choices"  # ... name, allowed
    AUTOMATION_STARTS_COMPONENT = "automation.starts_component"  # sequence
    CONFIG_UNKNOWN = "config.unknown"  # element, option
    CONFIG_DUPLICATE = "config.duplicate"  # element, option
    CONFIG_MISSING = "config.missing"  # element, option
    CONFIG_OUT_OF_RANGE = "config.out_of_range"  # element, option, min, max
    CONFIG_NOT_ALLOWED = "config.not_allowed"  # element, option, allowed
    # An option against the limits of the element's board (its profile), not of its driver.
    CONFIG_OUT_OF_BOARD_RANGE = "config.out_of_board_range"  # element, option, board, min, max
    # A number that neither the driver nor the board limits: any value would pass.
    CONFIG_UNLIMITED = "config.unlimited"  # element, option, board
    # Resources: what a board profile offers, given out to the elements wired to the board.
    BOARD_UNKNOWN_MODEL = "board.unknown_model"  # model, board
    PIN_NOT_ON_BOARD = "pin.not_on_board"  # pin, board
    PIN_RESERVED = "pin.reserved"  # pin, physical
    PIN_IN_USE = "pin.in_use"  # pin, physical, other
    PIN_CLAIMED_BY_BUS = "pin.claimed_by_bus"  # pin, physical, bus
    PIN_FUNCTION_UNAVAILABLE = "pin.function_unavailable"  # pin, physical
    PWM_CHANNEL_IN_USE = "pwm.channel_in_use"  # pin, physical, other
    BUS_NOT_ON_BOARD = "bus.not_on_board"  # bus, board
    BUS_NOT_I2C = "bus.not_i2c"  # bus, board
    I2C_ADDRESS_IN_USE = "i2c.address_in_use"  # address, bus, other
    SCHEMA_MISSING_FIELD = "schema.missing_field"  # field
    SCHEMA_UNKNOWN_FIELD = "schema.unknown_field"  # field
    SCHEMA_UNEXPECTED_FIELD = "schema.unexpected_field"  # field: of the format, not of this case
    # A value of the wrong type: one code per expected type, so every message reads naturally
    # in every language instead of quoting JSON Schema's type names.
    SCHEMA_EXPECTED_TEXT = "schema.expected_text"  # field
    SCHEMA_EXPECTED_INTEGER = "schema.expected_integer"  # field
    SCHEMA_EXPECTED_NUMBER = "schema.expected_number"  # field
    SCHEMA_EXPECTED_BOOLEAN = "schema.expected_boolean"  # field
    SCHEMA_EXPECTED_LIST = "schema.expected_list"  # field
    SCHEMA_EXPECTED_OBJECT = "schema.expected_object"  # field
    SCHEMA_NOT_ALLOWED = "schema.not_allowed"  # field, allowed
    SCHEMA_INVALID_ID = "schema.invalid_id"  # field
    SCHEMA_INVALID_VALUE = "schema.invalid_value"  # field
    SCHEMA_TOO_SHORT = "schema.too_short"  # field, min
    SCHEMA_TOO_LONG = "schema.too_long"  # field, max
    SCHEMA_TOO_FEW_ITEMS = "schema.too_few_items"  # field, min
    SCHEMA_TOO_MANY_ITEMS = "schema.too_many_items"  # field, max
    SCHEMA_DUPLICATE_ITEMS = "schema.duplicate_items"  # field
    SCHEMA_BELOW_MINIMUM = "schema.below_minimum"  # field, minimum
    SCHEMA_ABOVE_MAXIMUM = "schema.above_maximum"  # field, maximum
    SCHEMA_UNSUPPORTED_VERSION = "schema.unsupported_version"  # version, supported
    BOARD_DUPLICATE_PIN = "board.duplicate_pin"  # physical
    BOARD_POWER_PIN_WITH_GPIO = "board.power_pin_with_gpio"  # physical
    BOARD_INCOMPLETE_GPIO_PIN = "board.incomplete_gpio_pin"  # physical
    BOARD_DUPLICATE_GPIO = "board.duplicate_gpio"  # gpio
    BOARD_DUPLICATE_LINE = "board.duplicate_line"  # line
    BOARD_UNKNOWN_GPIO = "board.unknown_gpio"  # gpio
    BOARD_DUPLICATE_ID = "board.duplicate_id"  # id
    BOARD_DUPLICATE_LIMIT = "board.duplicate_limit"  # type, option
    BOARD_LIMITS_INVALID = "board.limits_invalid"  # type, option, min, max
    DRIVER_DUPLICATE_ACTION = "driver.duplicate_action"  # action
    DRIVER_DUPLICATE_PARAMETER = "driver.duplicate_parameter"  # parameter
    DRIVER_LIMITS_INVALID = "driver.limits_invalid"  # parameter, min, max
    DRIVER_DEFAULT_NOT_ALLOWED = "driver.default_not_allowed"  # parameter
    DRIVER_OPTIONAL_WITH_DEFAULT = "driver.optional_with_default"  # parameter
    DRIVER_UNKNOWN_SAFE_STATE = "driver.unknown_safe_state"  # action
    DRIVER_UNKNOWN_STATE_PARAMETER = "driver.unknown_state_parameter"  # action, parameter
    DRIVER_STATE_NOT_A_LEVEL = "driver.state_not_a_level"  # action, parameter
    DRIVER_DUPLICATE_TYPE = "driver.duplicate_type"  # type
    # Working out what a sequence does on its own (decision 0049).
    PREVIEW_UNKNOWN_SEQUENCE = "preview.unknown_sequence"  # id
    PREVIEW_OF_COMPONENT = "preview.of_component"  # sequence
    # Compiling a project into a deployment package, and reading one (decision 0024).
    PACKAGE_NO_BOARD = "package.no_board"
    PACKAGE_SEVERAL_BOARDS = "package.several_boards"  # boards
    PACKAGE_HASH_MISMATCH = "package.hash_mismatch"
    # A .primum file that is not taken (docs/specs/workspace.md).
    ARCHIVE_UNREADABLE = "archive.unreadable"
    ARCHIVE_TOO_MANY_FILES = "archive.too_many_files"  # max
    ARCHIVE_TOO_LARGE = "archive.too_large"  # max_mb
    ARCHIVE_UNSAFE_PATH = "archive.unsafe_path"  # path
    ARCHIVE_DUPLICATE_PATH = "archive.duplicate_path"  # path
    # An operation that cannot be applied to the project (docs/specs/operations.md).
    OPERATION_INVALID_TEXT = "operation.invalid_text"
    OPERATION_TOO_NESTED = "operation.too_nested"  # max
    OPERATION_SET_AND_CLEARED = "operation.set_and_cleared"  # field
    OPERATION_UNKNOWN_VARIABLE = "operation.unknown_variable"  # id
    OPERATION_UNKNOWN_CONSTANT = "operation.unknown_constant"  # id
    OPERATION_UNKNOWN_BOARD = "operation.unknown_board"  # id
    OPERATION_UNKNOWN_ELEMENT = "operation.unknown_element"  # id
    OPERATION_UNKNOWN_CLIP = "operation.unknown_clip"  # id
    OPERATION_ARGUMENT_REPEATED = "operation.argument_repeated"  # name
    OPERATION_WRONG_FILE_KIND = "operation.wrong_file_kind"  # path, extension
    OPERATION_UNKNOWN_FILE = "operation.unknown_file"  # id
    OPERATION_PATH_UNSAFE = "operation.path_unsafe"  # path
    OPERATION_UNKNOWN_FOLDER = "operation.unknown_folder"  # folder
    OPERATION_PATH_TAKEN = "operation.path_taken"  # path
    OPERATION_PATH_NOT_A_PROJECT_FILE = "operation.path_not_a_project_file"  # path
    OPERATION_PATH_CHANGES_TYPE = "operation.path_changes_type"  # path, extension


class Severity(StrEnum):
    """An error makes a project invalid; a warning is worth a look but does not."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Location:
    """Where a problem is: a file and a JSON Pointer inside it ("" is the whole file).

    ``file_id`` is the file's id once it is known: it identifies the file for good. ``path`` is
    where the caller found it, for display only (files reference each other by id).
    """

    path: PurePosixPath
    pointer: str = ""
    file_id: UUID | None = None


@dataclass(frozen=True)
class Issue:
    """One problem found in a project. Equal issues hash alike, so they can be deduplicated."""

    code: CoreErrorCode
    params: Mapping[str, ParamValue] = field(default_factory=dict[str, ParamValue])
    location: Location | None = None
    severity: Severity = Severity.ERROR

    # Written by hand because params is a mapping; dataclass keeps an explicit __hash__.
    def __hash__(self) -> int:
        return hash((self.code, frozenset(self.params.items()), self.location, self.severity))
