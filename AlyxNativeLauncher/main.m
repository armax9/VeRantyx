#import <Cocoa/Cocoa.h>

@interface Launcher : NSObject <NSApplicationDelegate, NSWindowDelegate>
@property NSWindow *window;
@property NSStackView *content;
@property NSStackView *sidebar;
@property NSTextField *statusLabel;
@property NSProgressIndicator *progress;
@property NSDictionary *inspection;
@property NSMutableDictionary *config;
@property NSTask *task;
@property NSMutableData *pending;
@property NSInteger step;
@property BOOL playing;
@property BOOL stopping;
@property NSPopUpButton *fidelity;
@property NSPopUpButton *language;
@property NSTextField *options;
@end

@implementation Launcher
- (NSColor *)accent { return [NSColor colorWithRed:1 green:.48 blue:.16 alpha:1]; }
- (NSString *)resources { return NSBundle.mainBundle.resourcePath; }
- (NSString *)python { return [[self resources] stringByAppendingPathComponent:@"package/runtime/python/bin/python3"]; }
- (NSTextField *)label:(NSString *)text size:(CGFloat)size weight:(NSFontWeight)weight {
    NSTextField *field = [NSTextField wrappingLabelWithString:text ?: @""];
    field.font = [NSFont systemFontOfSize:size weight:weight];
    field.textColor = NSColor.labelColor;
    return field;
}
- (NSButton *)button:(NSString *)title action:(SEL)action {
    NSButton *button = [NSButton buttonWithTitle:title target:self action:action];
    button.bezelStyle = NSBezelStyleRounded;
    button.controlSize = NSControlSizeLarge;
    button.enabled = self.task == nil;
    return button;
}
- (void)space:(CGFloat)height {
    NSView *spacer = [NSView new];
    [spacer.heightAnchor constraintEqualToConstant:height].active = YES;
    [self.content addArrangedSubview:spacer];
}
- (void)addText:(NSString *)text {
    NSTextField *field = [self label:text size:14 weight:NSFontWeightRegular];
    field.textColor = NSColor.secondaryLabelColor;
    [self.content addArrangedSubview:field];
    [field.widthAnchor constraintLessThanOrEqualToConstant:610].active = YES;
}
- (void)heading:(NSString *)text detail:(NSString *)detail {
    [self.content addArrangedSubview:[self label:text size:29 weight:NSFontWeightSemibold]];
    [self addText:detail];
    [self space:16];
}
- (NSStackView *)row:(NSArray<NSView *> *)views {
    NSStackView *row = [NSStackView stackViewWithViews:views];
    row.orientation = NSUserInterfaceLayoutOrientationHorizontal;
    row.spacing = 12;
    row.alignment = NSLayoutAttributeCenterY;
    [self.content addArrangedSubview:row];
    return row;
}
- (void)requirement:(NSString *)name valid:(BOOL)valid {
    NSTextField *symbol = [self label:valid ? @"✓" : @"○" size:17 weight:NSFontWeightSemibold];
    symbol.textColor = valid ? NSColor.systemGreenColor : [self accent];
    [self row:@[symbol, [self label:name size:15 weight:NSFontWeightRegular]]];
}
- (void)pathRow:(NSString *)path title:(NSString *)title selector:(SEL)selector {
    [self.content addArrangedSubview:[self label:title size:13 weight:NSFontWeightSemibold]];
    NSTextField *field = [NSTextField labelWithString:[path stringByAbbreviatingWithTildeInPath] ?: @"Not selected"];
    field.font = [NSFont systemFontOfSize:12];
    field.textColor = NSColor.secondaryLabelColor;
    field.lineBreakMode = NSLineBreakByTruncatingMiddle;
    [field.widthAnchor constraintEqualToConstant:400].active = YES;
    [self row:@[field, [self button:@"Browse…" action:selector]]];
}
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
 @try {
    self.config = [@{@"game":[NSHomeDirectory() stringByAppendingPathComponent:@"Games/Half-Life Alyx Native"],
                       @"depot":@"", @"fidelity":@"Auto", @"language":@"english", @"options":@"-novid"} mutableCopy];
    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,940,690)
                                            styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable
                                              backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"Alyx Native";
    self.window.delegate = self;
    self.window.minSize = NSMakeSize(900,650);
    self.window.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    NSView *root = self.window.contentView;
    NSStackView *layout = [NSStackView new];
    layout.orientation = NSUserInterfaceLayoutOrientationHorizontal;
    layout.alignment = NSLayoutAttributeTop;
    layout.spacing = 36;
    layout.translatesAutoresizingMaskIntoConstraints = NO;
    [root addSubview:layout];
    [NSLayoutConstraint activateConstraints:@[
        [layout.leadingAnchor constraintEqualToAnchor:root.leadingAnchor constant:28],
        [layout.trailingAnchor constraintEqualToAnchor:root.trailingAnchor constant:-28],
        [layout.topAnchor constraintEqualToAnchor:root.topAnchor constant:30],
        [layout.bottomAnchor constraintEqualToAnchor:root.bottomAnchor constant:-25]
    ]];
    self.sidebar = [NSStackView new];
    self.sidebar.orientation = NSUserInterfaceLayoutOrientationVertical;
    self.sidebar.alignment = NSLayoutAttributeLeading;
    self.sidebar.spacing = 14;
    [self.sidebar.widthAnchor constraintEqualToConstant:185].active = YES;
    [layout addArrangedSubview:self.sidebar];
    NSStackView *right = [NSStackView new];
    right.orientation = NSUserInterfaceLayoutOrientationVertical;
    right.alignment = NSLayoutAttributeLeading;
    right.spacing = 14;
    [layout addArrangedSubview:right];
    self.content = [NSStackView new];
    self.content.orientation = NSUserInterfaceLayoutOrientationVertical;
    self.content.alignment = NSLayoutAttributeLeading;
    self.content.spacing = 12;
    [right addArrangedSubview:self.content];
    NSView *spacer = [NSView new];
    [spacer.heightAnchor constraintGreaterThanOrEqualToConstant:10].active = YES;
    [right addArrangedSubview:spacer];
    self.statusLabel = [self label:@"Checking your Mac…" size:13 weight:NSFontWeightRegular];
    self.statusLabel.textColor = NSColor.secondaryLabelColor;
    [self.statusLabel.widthAnchor constraintLessThanOrEqualToConstant:620].active = YES;
    [right addArrangedSubview:self.statusLabel];
    self.progress = [NSProgressIndicator new];
    self.progress.style = NSProgressIndicatorStyleBar;
    self.progress.minValue = 0;
    self.progress.maxValue = 1;
    self.progress.indeterminate = NO;
    [right addArrangedSubview:self.progress];
    [self.progress.widthAnchor constraintEqualToAnchor:self.content.widthAnchor].active = YES;
    NSStackView *links = [NSStackView stackViewWithViews:@[
        [self button:@"Open Steam" action:@selector(openSteam:)],
        [self button:@"Open MoltenVR" action:@selector(openMolten:)],
        [self button:@"Show Log" action:@selector(showLog:)]
    ]];
    links.orientation = NSUserInterfaceLayoutOrientationHorizontal;
    links.spacing = 8;
    [right addArrangedSubview:links];
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [self render];
    [self run:@"inspect" extra:@[]];
 } @catch (NSException *exception) {
 NSAlert *alert=[NSAlert new];
 alert.messageText=@"Alyx Native could not open its interface.";
 alert.informativeText=exception.reason;
 [alert runModal];
 }
}
- (void)clearStack:(NSStackView *)stack {
    for (NSView *view in stack.arrangedSubviews.copy) {
        [stack removeArrangedSubview:view];
        [view removeFromSuperview];
    }
}
- (void)render {
    [self clearStack:self.sidebar];
    NSTextField *brand = [self label:@"ALYX NATIVE" size:20 weight:NSFontWeightBold];
    brand.textColor = [self accent];
    [self.sidebar addArrangedSubview:brand];
    [self.sidebar addArrangedSubview:[self label:@"for MoltenVR" size:13 weight:NSFontWeightRegular]];
    NSArray *titles = @[@"Requirements", @"Steam Account", @"Game Files", @"Native Runtime", @"Prepare Graphics", @"Play"];
    NSArray *keys = @[@"supportedOS", @"steam", @"depot", @"installed"];
    for (NSInteger i=0; i<titles.count; ++i) {
        NSString *prefix = @"";
        if (i<keys.count && [self.inspection[keys[i]] boolValue]) prefix = @"✓  ";
        NSButton *button = [NSButton buttonWithTitle:[prefix stringByAppendingString:titles[i]] target:self action:@selector(selectStep:)];
        button.tag = i;
        button.bordered = NO;
        button.alignment = NSTextAlignmentLeft;
        button.font = [NSFont systemFontOfSize:14 weight:i==self.step ? NSFontWeightSemibold : NSFontWeightRegular];
        button.contentTintColor = i==self.step ? [self accent] : NSColor.secondaryLabelColor;
        [self.sidebar addArrangedSubview:button];
    }
    [self clearStack:self.content];
    BOOL busy = self.task != nil;
    switch (self.step) {
        case 0:
            [self heading:@"Your Mac" detail:@"Run the native ARM64 version of Half-Life: Alyx through MoltenVR."];
            [self requirement:@"Mac with Apple Silicon" valid:[self.inspection[@"appleSilicon"] boolValue]];
            [self requirement:@"macOS 14.2 or later" valid:[self.inspection[@"supportedOS"] boolValue]];
            [self requirement:@"Steam for macOS" valid:[self.inspection[@"steam"] boolValue]];
            [self requirement:@"MoltenVR runtime" valid:[self.inspection[@"molten"] boolValue]];
            [self space:10];
            [self row:@[[self button:@"Get Steam…" action:@selector(getSteam:)],
                        [self button:@"Get MoltenVR…" action:@selector(getMolten:)]]];
            [self space:10];
            [self.content addArrangedSubview:[self button:@"Continue" action:@selector(next:)]];
            break;
        case 1:
            [self heading:@"Sign in to Steam" detail:@"Open the macOS Steam client and sign in to the account that owns Half-Life: Alyx."];
            [self addText:@"Steam handles your password and Steam Guard. Keep it open while setting up and playing."];
            [self.content addArrangedSubview:[self button:@"Open Steam" action:@selector(openSteam:)]];
            [self space:20];
            [self.content addArrangedSubview:[self button:@"I’m Signed In" action:@selector(next:)]];
            break;
        case 2:
            [self heading:@"Game files" detail:@"Use an existing Alyx installation, or choose where Steam should download a new copy."];
            [self pathRow:self.config[@"game"] title:@"Alyx folder" selector:@selector(chooseGame:)];
            [self row:@[[self button:@"Find Installed Game" action:@selector(refresh:)],
                        [self button:@"New Installation…" action:@selector(newGame:)]]];
            [self pathRow:self.config[@"depot"] title:@"Linux ARM64 depot (downloaded automatically)" selector:@selector(chooseDepot:)];
            [self requirement:@"Alyx content" valid:[self.inspection[@"content"] boolValue]];
            [self requirement:@"Linux ARM64 files" valid:[self.inspection[@"depot"] boolValue]];
            [self space:8];
            [self row:@[[self button:@"Download Game Files" action:@selector(download:)],
                        [self button:@"Continue" action:@selector(next:)]]];
            break;
        case 3:
            [self heading:@"Install native runtime" detail:@"Install the MoltenVR bridge, menu and input fixes, Linux libraries and shader preparation tools."];
            [self addText:@"The runtime is stored in the Alyx folder. Your own game files are used to prepare the interface and shader recipe."];
            [self requirement:@"Native runtime installed" valid:[self.inspection[@"installed"] boolValue]];
            [self space:12];
            [self.content addArrangedSubview:[self button:@"Install Runtime" action:@selector(install:)]];
            [self.content addArrangedSubview:[self button:@"Continue" action:@selector(next:)]];
            break;
        case 4:
            [self heading:@"Prepare graphics" detail:@"Alyx prepares known shaders before play and keeps them for later launches."];
            [self addText:@"Preparation runs inside the game. Keep Steam and MoltenVR open; put on the headset when graphics are ready. New materials can still compile as you play."];
            [self space:12];
            [self.content addArrangedSubview:[self button:@"Prepare and Play" action:@selector(play:)]];
            break;
        default: {
            [self heading:@"Play Alyx" detail:@"The render resolution follows your MoltenVR settings at startup."];
            self.fidelity = [NSPopUpButton new];
            [self.fidelity addItemsWithTitles:@[@"Auto",@"0",@"1",@"2",@"3",@"4",@"5",@"6",@"7",@"8"]];
            [self.fidelity selectItemWithTitle:self.config[@"fidelity"]];
            self.fidelity.enabled = !busy;
            self.fidelity.target = self;
            self.fidelity.action = @selector(saveOptions:);
            [self row:@[[self label:@"Fidelity" size:14 weight:NSFontWeightRegular], self.fidelity]];
            self.language = [NSPopUpButton new];
            [self.language addItemsWithTitles:@[@"English", @"Russian"]];
            [self.language selectItemAtIndex:[self.config[@"language"] isEqual:@"russian"] ? 1 : 0];
            self.language.enabled = !busy;
            self.language.target = self;
            self.language.action = @selector(saveOptions:);
            [self row:@[[self label:@"Game language" size:14 weight:NSFontWeightRegular], self.language]];
            [self.content addArrangedSubview:[self label:@"Launch options" size:13 weight:NSFontWeightSemibold]];
            self.options = [NSTextField textFieldWithString:self.config[@"options"] ?: @""];
            self.options.placeholderString = @"-novid";
            self.options.enabled = !busy;
            [self.options.widthAnchor constraintEqualToConstant:520].active = YES;
            [self.content addArrangedSubview:self.options];
            [self space:10];
            NSButton *play = [self button:@"Play" action:@selector(play:)];
            play.bezelColor = [self accent];
            NSButton *stop = [self button:@"Stop" action:@selector(stop:)];
            stop.enabled = self.playing && !self.stopping;
            stop.contentTintColor = NSColor.systemRedColor;
            [self row:@[play, stop, [self button:@"Open Game Folder" action:@selector(openFolder:)]]];
            break;
        }
    }
}
- (void)selectStep:(NSButton *)sender { self.step=sender.tag; [self render]; }
- (void)next:(id)sender { self.step=MIN(5,self.step+1); [self render]; }
- (void)configureExtra:(NSArray *)extra { [self run:@"configure" extra:extra]; }
- (void)choose:(NSString *)key newInstallation:(BOOL)isNew {
    if (self.task) return;
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseFiles = NO;
    panel.canChooseDirectories = YES;
    panel.canCreateDirectories = YES;
    panel.prompt = @"Choose Folder";
    panel.message = isNew ? @"Choose a parent folder for a new Half-Life Alyx Native installation." : @"Choose the folder containing the game directory.";
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response) {
        if (response!=NSModalResponseOK) return;
        NSString *path = panel.URL.path;
        if (isNew) path = [path stringByAppendingPathComponent:@"Half-Life Alyx Native"];
        self.config[key] = path;
        [self configureExtra:@[[@"--" stringByAppendingString:key],path]];
    }];
}
- (void)chooseGame:(id)sender { [self choose:@"game" newInstallation:NO]; }
- (void)newGame:(id)sender { [self choose:@"game" newInstallation:YES]; }
- (void)chooseDepot:(id)sender { [self choose:@"depot" newInstallation:NO]; }
- (void)refresh:(id)sender { [self run:@"inspect" extra:@[]]; }
- (void)download:(id)sender { [self run:@"download" extra:@[]]; }
- (void)install:(id)sender { [self run:@"install" extra:@[]]; }
- (void)saveOptions:(id)sender {
    if (self.task || !self.fidelity) return;
    self.config[@"fidelity"] = self.fidelity.titleOfSelectedItem;
    self.config[@"language"] = self.language.indexOfSelectedItem == 1 ? @"russian" : @"english";
    self.config[@"options"] = self.options.stringValue;
    [self configureExtra:@[@"--fidelity",self.config[@"fidelity"],@"--language",self.config[@"language"],@"--options",self.config[@"options"]]];
}
- (void)play:(id)sender {
    if (self.task) return;
    if (self.step==5 && self.options) {
        self.config[@"fidelity"] = self.fidelity.titleOfSelectedItem;
        self.config[@"language"] = self.language.indexOfSelectedItem == 1 ? @"russian" : @"english";
        self.config[@"options"] = self.options.stringValue;
    }
    [self openMolten:nil];
    self.playing = YES;
    self.step = 5;
    [self run:@"play" extra:@[@"--fidelity",self.config[@"fidelity"],@"--language",self.config[@"language"],@"--options",self.config[@"options"]]];
}
- (void)stop:(id)sender {
    if (!self.playing || self.stopping) return;
    self.stopping = YES;
    self.statusLabel.stringValue = @"Closing Alyx and saving its shader cache…";
    [self render];
    NSTask *stop = [NSTask new];
    stop.executableURL = [NSURL fileURLWithPath:[self python]];
    stop.arguments = @[[[self resources] stringByAppendingPathComponent:@"backend.py"],@"stop"];
    stop.standardOutput = [NSFileHandle fileHandleWithNullDevice];
    stop.standardError = [NSFileHandle fileHandleWithNullDevice];
    [stop launchAndReturnError:nil];
}
- (void)openApp:(NSString *)name website:(NSString *)website {
    NSString *path = [@"/Applications" stringByAppendingPathComponent:[name stringByAppendingString:@".app"]];
    if (![NSFileManager.defaultManager fileExistsAtPath:path])
        path = [[NSHomeDirectory() stringByAppendingPathComponent:@"Applications"] stringByAppendingPathComponent:[name stringByAppendingString:@".app"]];
    if ([NSFileManager.defaultManager fileExistsAtPath:path])
        [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:path]];
    else
        [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:website]];
}
- (void)openSteam:(id)sender { [self openApp:@"Steam" website:@"https://store.steampowered.com/about/"]; }
- (void)openMolten:(id)sender { [self openApp:@"MoltenVR" website:@"https://moltenvr.com/"]; }
- (void)getSteam:(id)sender { [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"https://store.steampowered.com/about/"]]; }
- (void)getMolten:(id)sender { [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"https://moltenvr.com/"]]; }
- (void)showLog:(id)sender {
    NSString *path = [NSHomeDirectory() stringByAppendingPathComponent:@"Library/Application Support/Alyx Native Launcher/last-operation.log"];
    if ([NSFileManager.defaultManager fileExistsAtPath:path])
        [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:path]];
}
- (void)openFolder:(id)sender { [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:self.config[@"game"]]]; }
- (void)handleEvent:(NSDictionary *)event {
    NSString *kind = event[@"event"];
    if ([kind isEqual:@"inspection"]) {
        self.inspection = event;
        self.statusLabel.stringValue = @"Ready.";
        [self.config addEntriesFromDictionary:event[@"config"]];
        [self render];
        if ([NSProcessInfo.processInfo.arguments containsObject:@"--qa-snapshots"]) {
            NSInteger original = self.step;
            for (NSInteger step=0; step<6; ++step) {
                self.step=step;
                [self render];
                [self.window.contentView layoutSubtreeIfNeeded];
                [self.window display];
                NSView *view=self.window.contentView;
                NSBitmapImageRep *bitmap=[view bitmapImageRepForCachingDisplayInRect:view.bounds];
                [self.window.appearance performAsCurrentDrawingAppearance:^{
                    [view cacheDisplayInRect:view.bounds toBitmapImageRep:bitmap];
                }];
                NSData *png=[bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
                [png writeToFile:[NSString stringWithFormat:@"/tmp/alyx-launcher-step-%ld.png",(long)step] atomically:YES];
            }
            self.step=original;
            [self render];
        }

    } else if ([kind isEqual:@"status"]) {
        self.statusLabel.stringValue = event[@"message"] ?: @"";
        if (event[@"progress"] != NSNull.null && event[@"progress"]) {
            self.progress.indeterminate = NO;
            self.progress.doubleValue = [event[@"progress"] doubleValue];
        }
        if ([event[@"message"] hasPrefix:@"Graphics ready."]) {
            self.step = 5;
            [self render];
        }
    } else if ([kind isEqual:@"error"]) {
        self.statusLabel.stringValue = event[@"message"] ?: @"The operation could not finish.";
        self.progress.indeterminate = NO;
        [self.progress stopAnimation:nil];
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"Alyx Native";
        alert.informativeText = event[@"message"] ?: @"The operation could not finish.";
        [alert beginSheetModalForWindow:self.window completionHandler:nil];
    }
}
- (void)run:(NSString *)action extra:(NSArray *)extra {
    if (self.task) return;
    NSMutableData *pending = [NSMutableData new];
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:[self python]];
    NSMutableArray *arguments = [@[[[self resources] stringByAppendingPathComponent:@"backend.py"],action] mutableCopy];
    for (NSUInteger i=0; i<extra.count; i+=2) {
        [arguments addObject:[NSString stringWithFormat:@"%@=%@",extra[i],extra[i+1]]];
    }
    task.arguments = arguments;
    NSPipe *pipe = [NSPipe pipe];
    task.standardOutput = pipe;
    task.standardError = pipe;
    self.task = task;
    self.progress.indeterminate = ![action isEqual:@"inspect"] && ![action isEqual:@"configure"];
    if (self.progress.indeterminate) [self.progress startAnimation:nil];
    NSFileHandle *handle = pipe.fileHandleForReading;
    __weak Launcher *weakSelf = self;
    handle.readabilityHandler = ^(NSFileHandle *file) {
        NSData *data = file.availableData;
        if (!data.length) { file.readabilityHandler = nil; return; }
        dispatch_async(dispatch_get_main_queue(), ^{
            Launcher *self = weakSelf;
            if (!self) return;
            [pending appendData:data];
            NSData *newline = [@"\n" dataUsingEncoding:NSUTF8StringEncoding];
            NSRange range;
            while ((range=[pending rangeOfData:newline options:0 range:NSMakeRange(0,pending.length)]).location != NSNotFound) {
                NSData *line = [pending subdataWithRange:NSMakeRange(0,range.location)];
                [pending replaceBytesInRange:NSMakeRange(0,range.location+1) withBytes:NULL length:0];
                NSDictionary *event = [NSJSONSerialization JSONObjectWithData:line options:0 error:nil];
                if (event) [self handleEvent:event];
            }
        });
    };
    task.terminationHandler = ^(NSTask *finished) {
        dispatch_async(dispatch_get_main_queue(), ^{
            Launcher *self = weakSelf;
            if (!self || self.task != finished) return;
            self.task = nil;
            self.playing = NO;
            self.stopping = NO;
            self.progress.indeterminate = NO;
            [self.progress stopAnimation:nil];
            [self render];
            if (![action isEqual:@"inspect"] && ![action isEqual:@"configure"])
                [self run:@"inspect" extra:@[]];
        });
    };
    NSError *error;
    if (![task launchAndReturnError:&error]) {
        self.task = nil;
        self.playing = NO;
        self.statusLabel.stringValue = error.localizedDescription;
    }
    [self render];
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    if (self.task) {
        NSAlert *alert=[NSAlert new];
        alert.messageText = self.playing ? @"Close Alyx before quitting the launcher." : @"Setup is still running.";
        alert.informativeText = self.playing ? @"Use Stop to close the game and save its shader cache." : @"Let the current operation finish before quitting.";
        [alert addButtonWithTitle:@"OK"];
        [alert runModal];
        return NSTerminateCancel;
    }
    return NSTerminateNow;
}
- (BOOL)windowShouldClose:(NSWindow *)sender {
    if (self.task) {
        [self applicationShouldTerminate:NSApp];
        return NO;
    }
    return YES;
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)visible {
    [self.window makeKeyAndOrderFront:nil];
    return YES;
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender { return self.task == nil; }
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        app.appearance=[NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
        __attribute__((objc_precise_lifetime)) Launcher *delegate = [Launcher new];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
