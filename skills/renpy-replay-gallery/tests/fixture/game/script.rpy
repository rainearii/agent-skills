label start:
    "Hello."
    call register_scene("picnic", char=amy)
    return

label picnic_scene(fast=False):
    "A picnic."
    return

label rooftop_scene:
    return

label helper:
    return

# call register_scene("commented_out")

screen extras():
    textbutton "Lake" action Replay("lake")
    textbutton "Gone" action Replay("missing_label")

label lake:
    return
