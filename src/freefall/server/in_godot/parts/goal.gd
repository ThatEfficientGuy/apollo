extends Area2D
## The end of the level: "You win!", or the next scene.

@export_file("*.tscn") var next_scene := ""


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if not body.is_in_group("player"):
		return
	if next_scene != "":
		get_tree().change_scene_to_file.call_deferred(next_scene)
		return
	set_deferred("monitoring", false)
	var layer := CanvasLayer.new()
	var words := Label.new()
	words.text = "You win!"
	words.add_theme_font_size_override("font_size", 96)
	words.add_theme_color_override("font_outline_color", Color.BLACK)
	words.add_theme_constant_override("outline_size", 16)
	words.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	words.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	words.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(words)
	get_tree().current_scene.add_child(layer)
