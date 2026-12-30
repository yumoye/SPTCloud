function [psfobj, sim] = sptcloud_parameters(file)
% Read the parameters of the web interface and prepare the point spread function.
% Adapted from SPTnet, (C) 2025-2026 Cheng Bi, Purdue University. See NOTICE.
    p = jsondecode(fileread(file));

    % The PSF toolbox expects a square number of Zernike terms. SPTnet uses 25.
    phase = zeros(1, 25);
    phase(1:numel(p.Zernike_Phase)) = p.Zernike_Phase;
    magnitude = zeros(1, 25);
    magnitude(1:numel(p.Zernike_Magnitude)) = p.Zernike_Magnitude;

    PRstruct.Zernike_phase = phase;
    PRstruct.Zernike_mag = magnitude;
    PRstruct.NA = p.NA;                            % numerical aperture
    PRstruct.Lambda = p.Lambda;                    % emission wavelength (micron)
    PRstruct.RefractiveIndex = p.RefractiveIndex;  % immersion medium
    PRstruct.Pupil.phase = zeros(128, 128);
    PRstruct.Pupil.mag = zeros(128, 128);
    PRstruct.SigmaX = p.OTFscale_SigmaX;           % Gaussian filter (1/micron)
    PRstruct.SigmaY = p.OTFscale_SigmaY;

    psfobj = PSF_zernike(PRstruct);
    psfobj.Boxsize = p.Image_dims;
    psfobj.Pixelsize = p.Pixelsize;                % micron
    psfobj.PSFsize = p.PSFsize;
    psfobj.nMed = p.nMed;                          % sample medium

    sim = p;
    % These have no field in the web interface. The values are the defaults of SPTnet.
    sim.Min_particles = 1;
    sim.Hurst_Range = [0.0001 0.9999];
    sim.D_Range = [0.001 0.5];
end
