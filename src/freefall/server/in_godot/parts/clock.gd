extends Label
## How long the game runs.

var _time := 0.0


func _process(delta: float) -> void:
	_time += delta
	text = "%d:%02d" % [int(_time) / 60, int(_time) % 60]
