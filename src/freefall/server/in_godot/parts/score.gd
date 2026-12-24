extends Label
## Counts points. Anything can add some: get_tree().call_group("score", "add", 1)

@export var words := "Score: "

var points := 0


func _ready() -> void:
	text = words + str(points)


func add(more: int) -> void:
	points += more
	text = words + str(points)
