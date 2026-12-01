#import <Cocoa/Cocoa.h>
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSImage *image=[[NSImage alloc] initWithSize:NSMakeSize(1024,1024)];
        [image lockFocus];
        [[NSColor colorWithRed:.075 green:.085 blue:.10 alpha:1] setFill];
        [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(32,32,960,960) xRadius:210 yRadius:210] fill];
        NSImage *headset=[NSImage imageWithSystemSymbolName:@"visionpro" accessibilityDescription:nil];
        headset=[headset imageWithSymbolConfiguration:[NSImageSymbolConfiguration configurationWithPointSize:650 weight:NSFontWeightRegular]];
        NSImage *tinted=[[NSImage alloc] initWithSize:NSMakeSize(704,450)];
        [tinted lockFocus];
        [headset drawInRect:NSMakeRect(0,0,704,450)];
        [[NSColor colorWithRed:1 green:.48 blue:.16 alpha:1] setFill];
        NSRectFillUsingOperation(NSMakeRect(0,0,704,450),NSCompositingOperationSourceAtop);
        [tinted unlockFocus];
        [tinted drawInRect:NSMakeRect(160,280,704,450)];
        [image unlockFocus];
        NSBitmapImageRep *bitmap=[NSBitmapImageRep imageRepWithData:image.TIFFRepresentation];
        [[bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[NSString stringWithUTF8String:argv[1]] atomically:YES];
    }
}
