import CoreServices
import Foundation

/// Runs an Organizer whenever macOS reports a change in the root folder. All work happens on one queue.
public final class Watcher {
    private let organizer: Organizer
    private let queue = DispatchQueue(label: "filesorter.watcher", qos: .utility)
    private let onEvents: ([Activity]) -> Void
    private let onStop: (String) -> Void
    private var stream: FSEventStreamRef?
    private var timer: DispatchSourceTimer?
    private var running = false, soon = false

    public init(
        organizer: Organizer, onEvents: @escaping ([Activity]) -> Void,
        onStop: @escaping (String) -> Void
    ) {
        self.organizer = organizer
        self.onEvents = onEvents
        self.onStop = onStop
    }

    public func start() {
        queue.async { [self] in
            guard !running else { return }
            running = true
            var context = FSEventStreamContext(
                version: 0, info: Unmanaged.passUnretained(self).toOpaque(), retain: nil,
                release: nil, copyDescription: nil)
            let callback: FSEventStreamCallback = { _, info, _, _, _, _ in
                Unmanaged<Watcher>.fromOpaque(info!).takeUnretainedValue().scan()
            }
            stream = FSEventStreamCreate(
                nil, callback, &context, [organizer.root.path] as CFArray,
                FSEventStreamEventId(kFSEventStreamEventIdSinceNow), 0.4,
                FSEventStreamCreateFlags(
                    kFSEventStreamCreateFlagFileEvents | kFSEventStreamCreateFlagWatchRoot))
            if let stream {
                FSEventStreamSetDispatchQueue(stream, queue)
                FSEventStreamStart(stream)
            }
            let t = DispatchSource.makeTimerSource(queue: queue)  // a slow safety net, for drives that report no changes
            t.schedule(deadline: .now() + 15, repeating: 15)
            t.setEventHandler { [weak self] in self?.scan() }
            t.resume()
            timer = t
            scan()
        }
    }

    /// Returns once any move in progress is finished; nothing moves afterwards.
    public func stop() { queue.sync { halt() } }

    public func update(rules: [Rule]) {
        queue.async { [self] in
            organizer.rules = rules
            scan()
        }
    }

    private func halt() {
        running = false
        timer?.cancel()
        timer = nil
        if let stream {
            FSEventStreamStop(stream)
            FSEventStreamInvalidate(stream)
            FSEventStreamRelease(stream)
        }
        stream = nil
    }

    private func scan() {
        guard running else { return }
        do {
            let result = try organizer.scan()
            if !result.events.isEmpty { onEvents(result.events) }
            if result.waiting && !soon {
                soon = true
                queue.asyncAfter(deadline: .now() + 1) { [weak self] in
                    self?.soon = false
                    self?.scan()
                }
            }
        } catch {
            halt()
            onStop("Can't read the root folder: \(error.localizedDescription)")
        }
    }
}
