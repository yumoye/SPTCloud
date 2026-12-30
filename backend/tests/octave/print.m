function image = print(fig, ~, ~)
% With gnuplot, Octave can print to a file only.
    file = [tempname() '.png'];
    here = fileparts(mfilename('fullpath'));
    rmpath(here);
    builtin('drawnow');
    print(fig, file, '-dpng', '-S640,640');
    addpath(here);
    image = imread(file);
    delete(file);
end
