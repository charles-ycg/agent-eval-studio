package studio.eval;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.SystemMessage;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.messages.UserMessage;
import org.springframework.ai.content.Media;
import org.springframework.util.MimeTypeUtils;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SpringAiTraceTest {
    @Test
    void exportToolExchange() throws IOException {
        var trace = SpringAiTrace.export(List.of(
            new SystemMessage("system-only"),
            UserMessage.builder().text("查询构建 B17 的结果").metadata(Map.of("internal", "private-value")).build(),
            AssistantMessage.builder().content("").toolCalls(List.of(
                new AssistantMessage.ToolCall("call17", "function", "get_build", "{\"id\":\"B17\"}")
            )).build(),
            ToolResponseMessage.builder().responses(List.of(
                new ToolResponseMessage.ToolResponse("call17", "get_build", "B17 通过")
            )).build(),
            new AssistantMessage("构建 B17 通过。")
        ));
        ObjectMapper json = new ObjectMapper();
        String serialized = json.writeValueAsString(trace);
        assertFalse(serialized.contains("system-only"));
        assertFalse(serialized.contains("private-value"));
        var nodes = json.readTree(serialized);
        assertEquals(4, nodes.size());
        assertEquals("call17", nodes.at("/1/toolCalls/0/id").asText());
        assertEquals("B17 通过", nodes.at("/2/responses/0/responseData").asText());
        assertEquals("构建 B17 通过。", nodes.at("/3/text").asText());
        json.writeValue(Path.of("target", "messages.json").toFile(), trace);
    }

    @Test
    void rejectMediaRatherThanDroppingEvidence() {
        var image = new Media(MimeTypeUtils.IMAGE_PNG, URI.create("https://example.invalid/image.png"));
        var user = UserMessage.builder().text("图片中有哪些信息？").media(image).build();
        assertThrows(IllegalArgumentException.class, () -> SpringAiTrace.export(List.of(user)));
    }

    @Test
    void rejectEmptyConversations() {
        assertThrows(IllegalArgumentException.class, () -> SpringAiTrace.export(List.of(new SystemMessage("ignored"))));
    }
}
