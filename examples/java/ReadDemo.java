import java.util.HashMap;
import java.util.Map;
import java.util.function.Function;
import java.util.function.Supplier;

/** 用 JDK 17 的接口、闭包和 try-with-resources 观察一次工具注册的生命周期。 */
public class ReadDemo {
    interface FileSystem {
        String read(String path);
    }

    interface Registration extends AutoCloseable {
        @Override void close();
    }

    static class Tools {
        private final Map<String, Function<String, String>> handlers = new HashMap<>();

        Registration register(String name, Function<String, String> handler) {
            if (handlers.putIfAbsent(name, handler) != null) {
                throw new IllegalStateException("重复注册 " + name);
            }
            System.out.println("+ " + name);
            return () -> {
                if (handlers.remove(name, handler)) System.out.println("- " + name);
            };
        }

        String call(String name, String path) {
            return handlers.get(name).apply(path);
        }
    }

    static String policy(boolean allowed, Supplier<String> next) {
        if (!allowed) return "拒绝访问 README.md";
        return next.get();
    }

    // Java 示例用词法作用域表示一次激活。Python 版本由运行时决定何时激活和停用。
    static void activate(FileSystem fs, Tools tools, boolean allowed) {
        try (var read = tools.register("read", fs::read);
             var length = tools.register("length", path -> Integer.toString(fs.read(path).length()))) {
            String result = policy(allowed, () -> tools.call("read", "README.md"));
            System.out.println(result);
        }
        if (!tools.handlers.isEmpty()) throw new AssertionError("有工具未注销");
    }

    public static void main(String[] args) {
        var tools = new Tools();
        Map<String, String> a = Map.of("README.md", "来自 A 的内容");
        Map<String, String> b = Map.of("README.md", "来自 B 的新内容");
        activate(a::get, tools, true);
        activate(b::get, tools, true);
        activate(path -> { throw new AssertionError("拒绝后仍然访问了文件"); }, tools, false);
    }
}
