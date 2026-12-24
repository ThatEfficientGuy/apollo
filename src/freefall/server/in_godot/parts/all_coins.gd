extends CanvasLayer
## "You win!" when the last coin is collected, or the next scene.

@export var words := "You win!"
@export_file("*.tscn") var next_scene := ""

var _had := false


func _ready() -> void:
	hide()


func _process(_delta: float) -> void:
	if not get_tree().get_nodes_in_group("coin").is_empty():
		_had = true
	elif _had:
		set_process(false)
		if next_scene != "":
			get_tree().change_scene_to_file.call_deferred(next_scene)
			return
		$Words.text = words
		show()
