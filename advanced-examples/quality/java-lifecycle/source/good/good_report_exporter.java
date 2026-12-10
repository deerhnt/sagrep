package example.reports;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.springframework.stereotype.Service;

@Service
public class ReportExporter implements AutoCloseable {
    private final ReportFormatter formatter;
    private final ReportPublisher publisher;
    private final ExecutorService executor;

    public ReportExporter(ReportFormatter formatter, ReportPublisher publisher) {
        this.formatter = formatter;
        this.publisher = publisher;
        this.executor = Executors.newSingleThreadExecutor();
    }

    public List<Future<?>> exportAll(List<Report> reports) {
        return reports.stream().map(report -> executor.submit(() -> export(report))).toList();
    }

    private void export(Report report) {
        Optional<String> rendered = formatter.render(report);
        publisher.publish(rendered.orElseThrow(() -> new IllegalStateException("report is empty")));
    }

    @Override
    public void close() {
        executor.shutdown();
        try {
            if (!executor.awaitTermination(Duration.ofSeconds(5).toMillis(), java.util.concurrent.TimeUnit.MILLISECONDS)) {
                executor.shutdownNow();
            }
        } catch (InterruptedException error) {
            executor.shutdownNow();
            Thread.currentThread().interrupt();
        }
    }
}