"""Shared package constants."""

VERSION = "0.9.1"

AST_GREP_BIN_PATH = "ast-grep"

VERBOSE_LEVEL_COMPACT = 1
VERBOSE_LEVEL_PRETTY = 2
VERBOSE_LEVEL_SYSTEM = 3
VERBOSE_LEVEL_CHOICES = (VERBOSE_LEVEL_COMPACT, VERBOSE_LEVEL_PRETTY, VERBOSE_LEVEL_SYSTEM)
LOG_LEVEL_CHOICES = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

YML_EXT = "yml"

CONFIG_SAG_DIR = ".sag"

CONFIG_FILENAME = "sag-config.json"
CONFIG_SGCONFIG_FILENAME = "sgconfig.yml"
DIR_RULES = ".rules"
DIR_RULES_GEN = ".gen"
DIR_COMPONENTS = "comps"
DIR_SCAN = "scan"
DIR_GIT = ".git"
FILENAME_GITIGNORE = ".gitignore"

FILENAME_SEPARATOR = "~"

CONFIG_FILTER = "filter"

RULE_FILE_RELATIVE_PATH_KEEP = "="

ENGINE_AST = "ast"
ENGINE_TEXT = "text"

LANGUAGE_RAW = "raw"

SEVERITIES = ("error", "warning", "info", "hint")
DEFAULT_EXCERPT_LINES_MAX = 5

RULE_COMPONENT = "component"
RULE_APPLY = "apply"
RULE_FILE_EXTENSIONS = "file_extensions"
RULE_OCCURS = "occurs"

META_FIND = "find"
META_OCCURS = "sagrep_occurs"

CMD_FIND_OPTIONS = {
	"mtime",
	"mmin",
	"name",
	"path",
	"regex",
	"iregex",
	"not",
	"size",
	"newermt",
}

OCCURS_COMPARISONS = ("gt", "gte", "lt", "lte", "eq", "ne")
OCCURS_OPERATOR = "operator"

CONFIG_DEFAULTS = {
   "env_path": None,
	"sgconfig_path": CONFIG_SGCONFIG_FILENAME,
	"rules_dir": DIR_RULES,
	"rules_gen_dir": DIR_RULES_GEN,
	"append_rules_paths": [],
	"filter": None,
	"find_opts": None,
	"find_bin_path": None,
	"ast_grep_bin_path": None,
	"no_rules_gen": False,
	"no_annotations": False,
	"use_gitignore": True,
	"separate": True,
	"legacy_path": False,
	"scan_paths": [],

	"output_text_max": 255,
	"output_lines_max": 255,
	"output_excerpt_lines_max": DEFAULT_EXCERPT_LINES_MAX,
	"color": False,
}
