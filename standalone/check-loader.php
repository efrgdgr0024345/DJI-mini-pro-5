<?php
// Optional temporary syntax check for the public loader, even when it cannot start.
// Upload beside loader.php, open once and remove after diagnosis. Never runs the loader.
@ini_set('display_errors', '0');
header('Cache-Control: no-store');
header('Content-Type: text/plain; charset=utf-8');
umask(0077);
$path = __DIR__.'/loader.php';
$line = 0;
if (PHP_VERSION_ID < 80100) {
    $code = 'PHP_VERSION';
    $help = 'Select PHP 8.1 or later for this site.';
} elseif (!is_file($path) || is_link($path) || !is_readable($path)) {
    $code = 'LOADER_FILE';
    $help = 'Upload loader.php into this same directory and check its read permissions.';
} elseif (!function_exists('token_get_all')) {
    $code = 'TOKENIZER';
    $help = 'Enable the PHP tokenizer extension.';
} else {
    $source = file_get_contents($path);
    try {
        token_get_all($source, TOKEN_PARSE);
        if (strpos($source,'<?php') !== 0 || strpos($source,'DESK_VERSION') === false ||
            strpos($source,'</body></html>') === false) {
            $code = 'UNEXPECTED_FILE';
            $help = 'Upload a complete unedited Survey Desk loader.php file.';
        } else {
            $code = 'SYNTAX_OK';
            $help = 'The public loader parses. Open loader.php to check storage and installation.';
        }
    } catch (Throwable $e) {
        $line = $e->getLine();
        $code = 'PUBLIC_LOADER_PARSE';
        $help = 'Replace loader.php using the unedited download. Check the domain PHP version.';
    }
}
$entry = sprintf("%s %s PHP=%d source=loader.php line=%d\n", gmdate('c'), $code, PHP_VERSION_ID, $line);
echo $entry, $help, "\n";
$log = __DIR__.'/survey-desk-errors.php';
$guard = "<?php http_response_code(404); exit; ?>\n";
$written = false;
if (!is_link($log) && (!file_exists($log) || (is_file($log) && filesize($log)<524288 &&
    file_get_contents($log,false,null,0,strlen($guard))===$guard))) {
    $written = @file_put_contents($log, (file_exists($log)?'':$guard).$entry, FILE_APPEND|LOCK_EX)!==false;
}
if (!$written && function_exists('error_log')) @error_log('Survey Desk '.trim($entry));
echo $written ? 'Saved survey-desk-errors.php. Read it in File Manager.' : 'Cannot save the local file. Check the hosting PHP error log.';
echo "\nRemove check-loader.php after this check.\n";
