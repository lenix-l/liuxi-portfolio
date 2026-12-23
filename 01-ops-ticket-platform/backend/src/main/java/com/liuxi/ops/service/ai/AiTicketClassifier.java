package com.liuxi.ops.service.ai;

/**
 * 工单智能分类：根据标题与描述给出故障分类与处理建议。
 */
public interface AiTicketClassifier {

    Classification classify(String title, String content);

    class Classification {
        private final String category;
        private final String suggestion;
        private final String source;

        public Classification(String category, String suggestion, String source) {
            this.category = category;
            this.suggestion = suggestion;
            this.source = source;
        }

        public String getCategory() {
            return category;
        }

        public String getSuggestion() {
            return suggestion;
        }

        public String getSource() {
            return source;
        }
    }
}
