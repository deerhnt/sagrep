package example.reports;

import java.util.List;
import java.util.Optional;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class ReportExporter {
    @Autowired
    private ReportFormatter formatter;

    private final ExecutorService primary = Executors.newSingleThreadExecutor();
    private final ExecutorService backup = Executors.newSingleThreadExecutor();

    public void exportAll(List<Report> reports) {
        for (Report report : reports) {
            primary.submit(() -> export(report));
            backup.submit(() -> export(report));
        }
    }

    private void export(Report report) {
        try {
            Thread.sleep(25);
            Optional<String> rendered = formatter.render(report);
            publish(rendered.get());
        } catch (InterruptedException error) {
            error.printStackTrace();
        } catch (RuntimeException ignored) {
        }
    }

    private void publish(String rendered) {
        System.out.println(rendered);
    }
}