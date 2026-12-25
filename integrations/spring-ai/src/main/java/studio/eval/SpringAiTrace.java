package studio.eval;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.Message;
import org.springframework.ai.chat.messages.SystemMessage;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.messages.UserMessage;
import org.springframework.ai.content.MediaContent;

/** Project completed text exchanges without system instructions, metadata or media. */
public final class SpringAiTrace {
    private SpringAiTrace() {}

    public static List<Map<String, Object>> export(List<? extends Message> messages) {
        List<Map<String, Object>> trace = new ArrayList<>();
        for (Message message : messages) {
            if (message instanceof SystemMessage) {
                continue;
            }
            if (message instanceof MediaContent media && !media.getMedia().isEmpty()) {
                throw new IllegalArgumentException("Only text exchanges are supported");
            }
            Map<String, Object> item = new LinkedHashMap<>();
            if (message instanceof UserMessage user) {
                item.put("messageType", "USER");
                item.put("text", user.getText());
            } else if (message instanceof AssistantMessage assistant) {
                item.put("messageType", "ASSISTANT");
                item.put("text", assistant.getText());
                item.put("toolCalls", List.copyOf(assistant.getToolCalls()));
            } else if (message instanceof ToolResponseMessage tool) {
                item.put("messageType", "TOOL");
                item.put("responses", List.copyOf(tool.getResponses()));
            } else {
                throw new IllegalArgumentException("Unsupported message type");
            }
            trace.add(item);
        }
        if (trace.isEmpty()) {
            throw new IllegalArgumentException("No conversation to export");
        }
        return trace;
    }
}
