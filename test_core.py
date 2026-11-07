
from jarvis_core import JARVIS

jarvis = JARVIS()

try:
    print("\nTesting JARVIS Core...\n")

    # Test 1: Memory access
    memories = jarvis.get_memories()
    print("Permanent memories:", len(memories["memories"]))

    # Test 2: Memory listing
    print(jarvis.process_command("LIST MEMORIES"))

    # Test 3: AI
    response = jarvis.ask("Hello JARVIS!")
    print("Response:", response)

finally:
    jarvis.shutdown()
