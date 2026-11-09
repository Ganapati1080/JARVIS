
from MEMORIES.memory_manager import (
    initialize_memory,
    start_conversation,
    save_message,
    get_recent_messages,
    add_memory,
    search_memories,
    archive_conversation,
    read_archive,
)

initialize_memory()

# Create conversation
conversation = start_conversation()

save_message(conversation, "user", "Hello JARVIS!")
save_message(conversation, "assistant", "Hello! Memory is working.")

print("\nRecent messages:")
print(get_recent_messages(conversation))

# Test long-term memory
add_memory(
    "JARVIS uses Ollama locally.",
    category="project",
    importance=9,
)

print("\nRetrieved memories:")
print(search_memories("Ollama JARVIS"))

# Test compression
print("\nArchiving...")
print(archive_conversation(conversation))

print("\nDecompressed archive:")
print(read_archive(conversation))

print("\nMEMORY TEST COMPLETE!")
